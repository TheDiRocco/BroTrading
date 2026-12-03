import json, sys
import httpx
import polymarket.clients.secure as secure_mod
from polymarket.clients._transport import SyncTransport
from polymarket._internal.actions.relayer.approvals import _required_trading_approvals
from polymarket.environments import PRODUCTION; PRODUCTION_CONFIG = PRODUCTION._config

CALLS = []
DEPLOYED = sys.argv[1] if len(sys.argv) > 1 else "true"
AUTH = sys.argv[2] if len(sys.argv) > 2 else "200"

def handler(request: httpx.Request) -> httpx.Response:
    host, path = request.url.host, request.url.path
    CALLS.append((request.method, host, path, dict(request.url.params)))
    if path == "/deployed":
        return httpx.Response(200, json={"deployed": DEPLOYED == "true"})
    if path == "/auth/api-key" and request.method == "POST":
        if AUTH == "400":
            return httpx.Response(400, json={"error": "key exists"})
        if AUTH == "403":
            return httpx.Response(403, json={"error": "Trading restricted in your region"})
        return httpx.Response(200, json={"apiKey": "11111111-2222-3333-4444-555555555555", "secret": "c2VjcmV0LXNlY3JldA==", "passphrase": "pass-phrase-xyz"})
    if path == "/auth/derive-api-key":
        return httpx.Response(200, json={"apiKey": "11111111-2222-3333-4444-666666666666", "secret": "ZGVyaXZlZA==", "passphrase": "derived-pass"})
    if path == "/v2/approvals":
        user = request.url.params["user"]
        erc20, erc1155 = _required_trading_approvals(PRODUCTION_CONFIG)
        rows = [{"token": a.token_address, "spender": a.spender, "standard": "ERC20", "approved": True, "amount": str(a.amount)} for a in erc20]
        rows += [{"token": a.token_address, "spender": a.operator, "standard": "ERC1155", "approved": True} for a in erc1155]
        return httpx.Response(200, json={"data": {"address": user, "chain_id": 137, "contracts": rows}})
    return httpx.Response(404, json={"error": "inconnu"})

class FakeTransport(SyncTransport):
    def __init__(self, *, base_url, **kw):
        kw.pop("client", None)
        super().__init__(base_url=base_url, client=httpx.Client(base_url=base_url, transport=httpx.MockTransport(handler)), **kw)

secure_mod.SyncTransport = FakeTransport
from polymarket import SecureClient
pk = "0x" + "4c" * 32
try:
    c = SecureClient.create(private_key=pk)
    print("wallet", c.wallet, c.wallet_type, c.signer)
    print("creds", type(c.credentials).__name__, c.credentials)
    st = c.get_trading_approvals_state()
    print("approvals", st.is_fully_approved, len(st.missing.erc20), len(st.missing.erc1155))
except Exception as e:
    print("EXC", type(e).__name__, e)
for x in CALLS: print(x)
