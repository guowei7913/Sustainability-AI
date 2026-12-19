"""固定連線 IP；每次轉址重新驗證，TLS 仍使用原主機名稱。"""
import ipaddress
import socket
import ssl
from urllib.parse import urljoin, urlsplit, urlunsplit

import urllib3

LIMIT = 24 * 1024**2


def fetch(url):
    for _ in range(4):
        if len(url) > 4096:
            raise ValueError("網址過長")
        p = urlsplit(url)
        if (p.scheme not in ("http", "https") or not p.hostname or p.username is not None
                or p.password is not None or p.port not in (None, 80, 443)
                or any(ord(c) < 33 or c == "\\" for c in url)):
            raise ValueError("只接受公開 HTTP(S) 網址與標準連接埠")
        port = p.port or (443 if p.scheme == "https" else 80)
        addresses = [ipaddress.ip_address(a[4][0]) for a in
                     socket.getaddrinfo(p.hostname, port, type=socket.SOCK_STREAM)]
        if not addresses or any(not a.is_global or a.is_multicast or a.is_reserved
                                or (a.version == 6 and (a not in ipaddress.ip_network("2000::/3") or a.sixtofour or a.teredo or a.ipv4_mapped
                                    or a in ipaddress.ip_network("64:ff9b::/96")))
                                for a in addresses):
            raise ValueError("拒絕非公開位址")
        ip = str(addresses[0])
        if p.scheme == "https":
            pool = urllib3.HTTPSConnectionPool(ip, port, server_hostname=p.hostname,
                    assert_hostname=p.hostname, ssl_context=ssl.create_default_context())
        else:
            pool = urllib3.HTTPConnectionPool(ip, port)
        with pool:
            response = pool.urlopen("GET", urlunsplit(("", "", p.path or "/", p.query, "")),
                headers={"Host": p.netloc, "Accept-Encoding": "identity"}, retries=False,
                redirect=False, timeout=urllib3.Timeout(connect=4, read=6), preload_content=False)
            try:
                if response.status in (301, 302, 303, 307, 308):
                    url = urljoin(url, response.headers["Location"])
                    if p.scheme == "https" and urlsplit(url).scheme != "https":
                        raise ValueError("拒絕降級轉址")
                    continue
                if response.status != 200 or response.headers.get("Content-Encoding", "identity") != "identity":
                    raise ValueError("來源未提供可讀取的未壓縮內容")
                if int(response.headers.get("Content-Length", 0)) > LIMIT:
                    raise ValueError("下載超過大小上限")
                body = response.read(LIMIT + 1, decode_content=False)
                if len(body) > LIMIT:
                    raise ValueError("下載超過大小上限")
                return body, url, response.headers.get("Content-Type", "")
            finally:
                response.close()
    raise ValueError("重新導向過多")
