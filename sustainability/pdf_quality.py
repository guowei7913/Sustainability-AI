"""逐項核對引文能支持的內容，與字串匹配及模型判讀分開。"""
import re

from .pdf_checks import projected, field, normalize


# 以實際引文核對，不以模型自行填寫的證據用途代替原文。
FACETS = {
    "D1": (("報導期間", r"(?:19|20)\d{2}|FY\d{2}"),
           ("納入實體", r"(?:涵蓋|納入|包含|範圍|邊界|covers?|includes?|boundary).{0,65}(?:公司|營運|據點|廠|總部|集團|subsidiar|sites|operations|group)")),
    "D2": (("重大影響", r"衝擊|影響|風險|impact|risk"), ("管理作法",r"管理|減緩|改善|管控|執行|監測|追蹤|mitigat|managed|monitor")),
    "E1": (("排放類別",r"範疇[一二三123]|類別[一二三四五六1-6]|直接排放|scope\s*[123]|direct emissions"),
           ("排放量與單位",r"[\d,.]+\s*(?:公噸|公斤|噸|tonnes?|(?:kg|t|mt)\s*CO2)|(?:公噸|公斤|噸|tonnes?|(?:kg|t|mt)\s*CO2e?).{0,12}\d")),
    "E2": (("執行措施",r"持續增加採購(?:綠電|再生能源)|更新節能(?:燈具|設備)|汰換|導入|施作|改造|安裝|累計建置|完成|改善|installed|implemented|replaced"),
           ("量化實績",r"\d[\d,.]*\s*(?:%|萬?度|公噸|公斤|噸|立方|[kmg]wh|[gt]j|tco2|m3)|PUE[^。]{0,80}(?:優化至|降至|實測|實績|為|達|was|to)\s*\d+\.\d+")),
    "S1": (("受益對象",r"保戶|客戶|員工|同仁|人員|勞工|職員|學生|學員|社區|供應商|employees|workers|students|community"),
           ("實際措施",r"舉辦|辦理|提供|參訓|受訓|開設|完成|參加|培訓|補助|訓練|推動|trained|provided|implemented")),
    "S2": (("量化結果", r"\d[\d,.]*\s*(?:%|人|小時|件|hours|employees)|(?:比率|頻率|rate)\s*[\d.]+"),
           ("比較依據",r"較|去年|相較|同期|增加|升至|降至|降低|減少|比較|20\d\d.{1,40}20\d\d|compared|versus|increase|decrease")),
    "G1": (("監督主體",r"董事|委員會|執行長|board|committee"),("具體職責",r"審議|監督|核准|負責|督導|職責|oversight|oversee|approv")),
    "G2": (("執行紀錄",r"\d+(?:次|件)|完成|會議紀錄|留存紀錄|已執行|召開|20\d\d年內部稽核|meetings?|record|completed"),("後續追蹤",r"(?:每半年|每季|定期|每年)[^。;]{0,18}向董事會報告[^。;]{0,20}(?:執行情形|達成狀況|執行成果)|成果報告須經[^。;]{1,24}委員會審議後,向上提報至董事會|追蹤|改善|複查|矯正|結案|follow.up|remediat|corrective")),
    "T1": (("基準值",r"(?:基準|基期|baseline|base year).{0,35}\d|20\d\d年為\s*\d"),
           ("期限與目標",r"20\d{2}.{0,35}(?:%|淨零|目標|降至|減量|net zero|target)|(?:目標|target).{0,35}20\d\d")),
    "T2": (("當期進度",r"達成率|實績|已完成|未達|達標|達成情形|progress|achieved|missed"),
           ("差距處理",r"改善|調整|補強|差距|原因|修正|corrective|adjust|gap")),
    "Q1": (("方法",r"計算|加總|換算|係數|量測|公式|calculation|factor|measured|1\s*(?:kcal|kWh|GJ)\s*=\s*[\d.]+\s*(?:kWh|GJ|MJ)"),
           ("資料來源",r"紀錄|帳單|電表|系統|發票|公告|來源|records?|invoice|meter|source")),
    "Q2": (("跨期口徑",r"歷年|各年|年度統計|重編|基準年|跨期|comparab|restate|base year"),
           ("確信標的與範圍",r"確信(?:標的|範圍)?(?:涵蓋|包括|限於|不包含)|assurance.{0,40}(?:selected|covers)|未(?:取得|進行|委託).{0,10}確信")),
}

# 只共用要件名稱。引文比對的正規表示式不參與評級。
REQUIREMENTS = {code: [name for name,_ in pair] for code,pair in FACETS.items()}
REQUIREMENT_STATES = ("充分揭露","部分揭露","明示缺失","未知","不適用")


TASKS = {
    "D1":"列示各合併實體、納入指標與排除理由，逐一勾稽合併清單",
    "D2":"逐項連結重大衝擊、管理措施與成效指標，核對矩陣和管理表",
    "E1":"分列各範疇實際排放量、單位及係數版本，與原始清冊核對",
    "E2":"按專案列出基期、預估與實測節能量，按電表紀錄重算差額",
    "S1":"列出每項措施的對象、執行日期及參與人次，以簽到紀錄核對",
    "S2":"補列同口徑前期值、分母及本期值，以原始人數重算比率",
    "G1":"將各監督職責連結至章程條次與決議日期，逐項核對授權",
    "G2":"列出決議、責任人、期限與結案紀錄，逐案核對未結事項",
    "T1":"逐項列示基準年實績、目標值及期限，重算目標降幅",
    "T2":"列示目標與實績差額、原因及補正期限，逐項核對執行進度",
    "Q1":"逐項記錄資料來源、公式與係數版本，抽取一筆原始紀錄重算",
    "Q2":"逐年對照口徑變更與重編數，按確信意見書逐項核對納入及排除指標",
}


def missing_facets(code, quotes, reason):
    texts = [normalize(q) for q in quotes if q]
    # 不讓下一句預估或否定敘述抹去本期實績。保留同句條件及否定語境。
    if code in ("E2","S2","G2"):
        texts = [part for q in texts for part in re.split(r"[。！？]|(?<=[.!?])\s+(?=[A-Z])",q) if part]
    if code in ("E2","S2"):
        texts = [q for q in texts if not projected(q)]
    if code=="E2":
        texts = [q for q in texts if not re.search(r"尚未|未曾|未能|尚無|未執行|未更新|未採購|擬於|計畫於|規劃|預定",q)]
    if code=="G2":
        texts = [q for q in texts if not re.search(r"尚未|未向董事會|未提報|未經|預計|尚無|未召開",q)]
    missing = [label for label, pattern in FACETS.get(code,())
               if not any(re.search(pattern,q,re.I) for q in texts)]
    if code == "E1":
        for number, numeral in enumerate("一二三",1):
            pattern = rf"(?:範疇|scope)\s*[{number}{numeral}]"
            if re.search(pattern,reason,re.I) and not any(re.search(pattern,t,re.I) for t in texts):
                missing.append(f"範疇{numeral}數據")
    return missing


def recommendation(code, advice, status, confirmed, missing, context=""):
    if code not in TASKS:
        return advice
    label = "已證實缺失補正" if confirmed else ("選擇性改善" if status=="充分" and not missing else "補證與核對")
    if len(advice.strip()) < 12 or not re.search(r"核對|勾稽|重算|比對|驗收|抽查|對帳|查核|列示|補列|追蹤|驗證|揭露|說明|明細|清單|每季|每年",advice):
        owner = {"D":"永續報告編製","E":"環境管理","S":"人力資源","G":"公司治理","T":"目標管理","Q":"資料管理"}[code[0]]
        if code in ("S1","S2") and re.search(r"客戶|客服|公平待客|普惠|保戶|微型保險|金融友善|金融消費評議|評議率",context):
            if code=="S1" and re.search("承保|保戶|保險",context):
                return f"建議由商品管理單位按方案核對承保及受益對象，列示各方案件數、去重人數與統計期間，逐筆回溯承保紀錄。（{label}）"
            if code=="S1":
                return f"建議由客戶服務單位按方案核對受益對象及無障礙措施，逐項列示服務日期與使用人次。（{label}）"
            return f"建議由客戶服務單位分列申訴與滿意度統計，各期列出件數、分母及倍率，逐項重算並核對服務台帳。（{label}）"
        advice = f"建議由{owner}職能{TASKS[code]}，記錄核對結果。"
    return f"{advice}（{label}）"


EXTERNAL_LIMIT = "外部原件未查閱，僅能核對本份 PDF，對外一致性待確認。"


def qualify(text):
    """本流程僅讀取上傳文件，不能替外部比對背書。"""
    external = r"年報|財務報表|財務報告|財報|會計師確信報告附表|歷史公佈資料|觀測站|政府資料庫|官方|外部資料|主管機關網站|annual report|database|financial statements|government|external sources"
    claim = r"一致|吻合|相符|比對|核實|確認|查閱|查證|核對|查詢|呼應|verified|consistent|matched|checked|inspected|confirmed"
    sentences = re.split(r"(?<=[。！？\n])|(?<=\.)\s+",text)
    for i, sentence in enumerate(sentences):
        if re.search(external,sentence,re.I) and re.search(claim,sentence,re.I):
            sentences[i] = EXTERNAL_LIMIT
    return re.sub(r"(?<![不未])符合(?:GRI|SASB|IFRS|法規)(?:要求|規定)", "適用性及符合情形待逐項核實", "".join(sentences))
