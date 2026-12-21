from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError
import pytest
from sustainability.provider import GeminiProvider


@pytest.mark.parametrize("codes,calls,start", [([503,200],2,1),([503,503],2,1),([429],1,1),([503],1,5)])
def test_retry_budget(codes,calls,start):
    p=GeminiProvider({"GEMINI_API_KEY":"test"},authorized=True)
    state={"calls":start}
    outcomes=[HTTPError("",c,"",{},None) if c!=200 else BytesIO(
        b'{"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":"{}"}]}}]}') for c in codes]
    with patch("sustainability.provider.build_opener") as transport, patch("sustainability.provider.sleep") as pause, patch("sustainability.provider.reserve_call") as quota:
        transport.return_value.open.side_effect=outcomes
        if codes[-1]==200:
            assert p._request({},"test",20,retry_state=state)=={}
        else:
            with pytest.raises(ValueError,match=str(codes[-1]) if codes[-1]!=429 else "額度"):
                p._request({},"test",20,retry_state=state)
        assert transport.return_value.open.call_count==quota.call_count==calls
        assert state["calls"]==start+calls-1 and pause.call_count==calls-1
