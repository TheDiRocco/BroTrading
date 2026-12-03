# Polymarket integration: API research (read-only)

Prepared 2026-12-03 for BroTrading (Python 3.13, NautilusTrader 2.0.0rc10). No network calls were made.
Every claim cites `file:line`. "[intro]" means it was checked by a local Python run with
`/home/user/BroTrading/.venv/bin/python -I`, POLYMARKET_* env vars removed and all URLs on 127.0.0.1.

## Path prefixes and source versions

| Prefix | Path | Version |
|---|---|---|
| `SDK/` | `/home/user/BroTrading/.venv/lib/python3.13/site-packages/polymarket/` | installed `polymarket-client` 0.20.0 (`SDK/version.py:8`) |
| `PMC/` | `/home/user/BroTrading/.ahhh/run/tmp/oss/pm-py-sdk/` | clone at `b93b8ab` (2026-12-02), **0.21.0** (`PMC/pyproject.toml:7`) |
| `NT/` | `crates/adapters/polymarket/` in `/home/user/BroTrading/.ahhh/run/tmp/oss/nautilus` | **read at tag `v2.0.0rc10` = `09d9233`** with `git show v2.0.0rc10:<path>` |
| `NTD/` | `NT/test_data/` | identical at rc10 and HEAD, so working-tree paths are valid |
| `MODEL/` | `crates/model/src/instruments/binary_option.rs` | tag v2.0.0rc10 |
| `DOC` | `/home/user/BroTrading/.ahhh/run/tmp/docs10/docs/integrations/polymarket.md` | rc10 docs |
| `PYI` | `.venv/lib/python3.13/site-packages/nautilus_trader/adapters/polymarket/__init__.pyi` | installed rc10 stubs |

**Version notes.**
- The Nautilus clone HEAD is `c448352` (2026-12-02, crate `2.0.0rc11`), one commit past rc10, changing 28 polymarket files (+4243/−673). All Rust line numbers below come from the rc10 tag.
- The SDK clone 0.21.0 differs from the installed 0.20.0 (`PMC/CHANGELOG.md:3-30`): RTDS streams and `rtds_ws_url` removed; `list_market_clarifications` added and `get_order` raises on 404 (0.20.1); JSON `error` identifiers used as fallback error codes (`PMC/src/polymarket/clients/_transport.py:577-598`). Nothing below relies on them; all SDK citations are 0.20.0.

---

## A. SDK onboarding (polymarket-client 0.20.0)

### A1. L2 API credentials (key / secret / passphrase)

There is no public "derive only" method. Credentials come from the secure-client factory:
- `SecureClient.create(*, private_key, wallet=None, environment=PRODUCTION, credentials=None, api_key=None, nonce=0, logger=None, on_rate_limit_update=None) -> SecureClient` (`SDK/clients/secure.py:717-728`). The async twin `await AsyncSecureClient.create(...)` takes the same arguments (`SDK/clients/async_secure.py:821-832`).
- Calling `SecureClient(...)` directly raises "Use SecureClient.create" (`secure.py:698-699`).
- Read the result with `client.credentials -> ApiKeyCreds` (`secure.py:937-940`). `ApiKeyCreds(key ← "apiKey", passphrase, secret)` is a pydantic model (`SDK/models/clob/api_key.py:13-16`), exported as `polymarket.ApiKeyCreds` (`SDK/__init__.py:28`).

What `create` does over the network, in order:
1. **Wallet resolution** (`secure.py:3533-3555`). With `wallet=None` it makes a **READ**: relayer `GET /deployed?address=<legacy UUPS deposit wallet>&type=WALLET` (`SDK/_internal/actions/relayer/deployed.py:23-33`). If that wallet is deployed it is used; otherwise the locally computed beacon Deposit Wallet address is used. An explicit `wallet` means no I/O (`secure.py:3540-3541`).
2. **Credentials** (`secure.py:3503-3530`).
   - If `credentials` are given, it validates them with a **READ**, `GET /auth/api-keys` with L2 headers (`secure.py:3570-3590`; `SDK/_internal/actions/auth.py:143-145`). Active credentials are reused; on a 401 it falls through to the signing path below.
   - Otherwise it signs the EIP-712 `ClobAuth` message, domain `ClobAuthDomain` v1, chain 137 (`SDK/_internal/l1_auth.py:19-45,55-71`; `secure.py:3523-3529`), then calls `create_or_derive_api_key_sync` (`auth.py:132-140`): a **WRITE** `POST /auth/api-key` with L1 headers (`auth.py:122-125`), and only on **HTTP 400** a **READ** `GET /auth/derive-api-key` (`auth.py:127-130`). Any other error is re-raised (`auth.py:138-139`).
   - `nonce` selects the key slot and cannot be combined with `credentials` (`secure.py:779-781`).
3. **Wallet readiness** (`secure.py:3427-3444`). EOA: nothing. Otherwise a **READ** `GET /deployed`; a missing Deposit Wallet triggers a **WRITE** gasless deploy (A2); a missing Proxy or Safe raises `UserInputError`.

Other L2 calls: `fetch_api_keys()` READ (`secure.py:1987-1989`); `delete_api_key()` WRITE `DELETE /auth/api-key` (`secure.py:1991-1993`; `auth.py:148-149`); `create_builder_api_key()` WRITE (`secure.py:1995-1997`).

L2 headers: `POLY_ADDRESS` (the **signer**, not the funder), `POLY_API_KEY`, `POLY_PASSPHRASE`, `POLY_SIGNATURE` (HMAC), `POLY_TIMESTAMP` (`secure.py:3611-3630`).

Nautilus alternative: the Rust bin `polymarket-create-api-key` reads `POLYMARKET_PK`, calls `create_or_derive_api_key(&pk, 0, None)` and **prints the key, secret and passphrase in clear** (`NT/bin/create_api_key.rs:16-48`; `DOC:337-354`).

### A2. Funder address per signature type; Deposit Wallet deployment

**Signature types.** `EOA→0`, `POLY_PROXY→1`, `GNOSIS_SAFE→2`, `DEPOSIT_WALLET→3` (`SDK/_internal/wallet.py:20,30-35`; `signature_type_for` `:68`). Signer types are `OWNER | SESSION_KEY` (`:21`).

**Address derivation** is local CREATE2, no I/O: `derive_proxy_wallet_address` (`wallet.py:72`), `derive_safe_wallet_address` (`:84`), `derive_uups_deposit_wallet_address` (legacy, `:90`), `derive_beacon_deposit_wallet_address` (current, `:97`). These live only in `polymarket._internal.wallet` (no `derive_` export in `SDK/__init__.py`). Factories are fixed in `SDK/environments.py:82-90`.

**Classification** (`wallet.py:154-189`): `wallet == signer` → EOA; beacon/UUPS match → DEPOSIT_WALLET; proxy match → POLY_PROXY; safe match → GNOSIS_SAFE; anything else → `SESSION_KEY` + `DEPOSIT_WALLET` (`:160-163`, marked "TEMP"). Exposed as `client.wallet`, `wallet_type`, `signer` (`secure.py:921-935`). The **funder** (Nautilus term) is `client.wallet`; when `wallet` is omitted it defaults to the signer's Deposit Wallet (`secure.py:733`).

**Deployment check.** Relayer READ `GET /deployed?address=..&type=WALLET|PROXY|SAFE` → bool (`deployed.py:23-33`; type map `secure.py:3558-3566`).

**Deploy.** `_deploy_default_deposit_wallet` (`secure.py:3446-3457`) calls `submit_deposit_wallet_create_sync` (`SDK/_internal/actions/relayer/gasless.py:682-709`):
- Gasless relayer **WRITE** `POST /submit` (`relayer/submit.py:34`) with `{"type":"WALLET-CREATE","from":signer,"to":deposit_wallet_factory}`, then `.wait()` polling (`secure.py:3457`).
- It **requires `api_key=`** (`BuilderApiKey | RelayerApiKey`, `SDK/auth.py:55`), else `UserInputError` (`gasless.py:687-691`).
- `SecureClient.create` triggers it implicitly (`secure.py:757-761`). `setup_gasless_wallet()` and `is_gasless_ready()` are deprecated no-ops (`secure.py:2842-2855`).

**Nautilus** `resolve_maker_address` (`NT/src/execution/mod.rs:279-310`): Eoa → funder defaults to the signer and must equal it; PolyProxy, PolyGnosisSafe, Poly1271 → funder required and must differ from the signer. Nautilus never derives or deploys the wallet. Signature-type table: `DOC:147-163`.

### A3. Trading approvals

**Read (indexed).** `SecureClient.get_trading_approvals_state(*, wallet=None) -> TradingApprovalsState` (`secure.py:2800-2813`); `PublicClient.get_trading_approvals_state(*, wallet)` (`SDK/clients/public.py:743-754`). Endpoint: data API `GET /v2/approvals?user=<wallet>` (`SDK/_internal/actions/relayer/approvals.py:33-49`); owner and `chain_id==137` are checked (`approvals.py:52-66`). The state may lag recent grants (`secure.py:2801-2806`).

**Set (WRITE).** `SecureClient.setup_trading_approvals() -> SyncDeprecatedTransactionHandle` (`secure.py:2815-2840`):
- Re-reads state over Polygon RPC with an `eth_call` batch (`approvals.py:155-166`; RPC `SDK/environments.py:110`) and builds only the missing calls (`approvals.py:169`).
- EOA: broadcasts each call directly and waits (`secure.py:2830-2834`). Smart wallet: one relayed gasless transaction, which needs `api_key` (`secure.py:2835-2839`; `gasless.py:450-453`).
- Whether the EOA path needs POL for gas is not determined.

**State object** (`SDK/models/trading.py:8-37`, frozen dataclasses):
```
TradingApprovalsState(missing: MissingTradingApprovals, is_fully_approved: bool)
MissingTradingApprovals(erc20: tuple[Erc20TradingApproval,...]=(), erc1155: tuple[Erc1155TradingApproval,...]=())
Erc20TradingApproval(token_address, spender, amount: int)   # amount = MAX_UINT256
Erc1155TradingApproval(token_address, operator)
```

**Required set** (`approvals.py:246-330`): pUSD allowances to the standard and neg-risk exchanges, the collateral adapters, the protocol-v2 router, exchange_v3 and the perps deposit contract; CTF and PositionManager operator approvals for the exchanges, adapters, auto-redeem operator, and binary and neg-risk modules.

**CLOB cache.** `get_balance_allowance(asset_type=COLLATERAL|CONDITIONAL|CONDITIONAL-V2, asset_id=..)` → `BalanceAllowance(balance: int, allowances: dict[str,int])` in base units (`secure.py:2162-2182`; `SDK/models/clob/account.py:241-245`), via `GET /balance-allowance`; refresh is `/balance-allowance/update` (`SDK/_internal/actions/account.py:252,274`).

### A4. Sync and async clients, HTTP library, injection and test doubles

| Client | Constructor | Source |
|---|---|---|
| `PublicClient` | `PublicClient(environment=PRODUCTION, *, logger=None)` | `SDK/clients/public.py:515-529` |
| `AsyncPublicClient` | `AsyncPublicClient(environment=PRODUCTION, *, logger=None)` | `SDK/clients/async_public.py:568-573` |
| `SecureClient` | `.create(...)` only | `SDK/clients/secure.py:717-762` |
| `AsyncSecureClient` | `await .create(...)` | `SDK/clients/async_secure.py:821-832` |

- All four are context managers (`secure.py:1021-1060`).
- HTTP library **httpx** (`SDK/clients/_transport.py:13`), dependency `httpx[http2]` (`.../polymarket_client-0.20.0.dist-info/METADATA:27`), HTTP/2 on by default (`_transport.py:40-45`). Timeouts: connect 5 s, read 10 s, write 10 s, pool 2 s (`_transport.py:36`).

**Base URLs.** No public argument, and `Environment(...)` raises `TypeError` (`SDK/environments.py:68`). The private helper works: `polymarket._internal.environment.create_environment(name=..., config=dataclasses.replace(PRODUCTION_CONFIG, clob_url=..., gamma_url=...))` (`SDK/_internal/environment.py:17-21`), as the SDK's integration tests do (`PMC/tests/integration/_environment.py:11,221`).

**httpx client/transport.** The public clients do not accept one; each builds `SyncTransport(base_url=..., logger=...)` internally (`public.py:525-528`; `secure.py:848-886`). `SyncTransport(*, base_url, options=None, logger=None, client: httpx.Client|None=None, header_resolver=None, on_rate_limit_update=None)` does (`_transport.py:47-70`); `AsyncTransport` likewise with `httpx.AsyncClient` (`_transport.py:174-190`). `TransportOptions` has no transport field (`_transport.py:39-45`).

**Test doubles** (none are public API):
- **(a) Replace `_ctx`**, the SDK's own pattern; `client._ctx` is a frozen dataclass (`SDK/_internal/context.py:21-71`):
  ```python
  t = SyncTransport(base_url="https://clob.test",
                    client=httpx.Client(base_url="https://clob.test", transport=httpx.MockTransport(handler)))
  client._ctx = dataclasses.replace(client._ctx, clob=t)   # also gamma, data, rfq; secure: secure_clob, relayer, rpc ...
  ```
  Examples: `PMC/tests/unit/test_rewards_transport_sync.py:43-48`, `PMC/tests/unit/test_order_market_data.py:37-42`. For a secure client the tests call private `SecureClient._create(private_key=..., wallet=<signer>, credentials=FAKE, validate_credentials=False)`, which does **no network I/O**: the explicit wallet skips `/deployed`, `validate=False` skips `/auth/*`, and `_create` skips `_ensure_wallet_ready` (`secure.py:764-826,3513-3521,3540-3541`; `PMC/tests/unit/test_secure_auth_sync.py:110-117`).
- **(b) Monkeypatch** `polymarket.clients.public.SyncTransport` / `polymarket.clients.secure.SyncTransport` (imported at `public.py:38`, `secure.py:130`) with a factory passing `client=httpx.Client(transport=MockTransport(...))`. Derived from the signature above; not exercised.

### A5. Exceptions and secret exposure

**Exceptions** (`SDK/errors.py`), base `PolymarketError` (`:13`):
- `UserInputError` (`:17`); `UnexpectedResponseError` (`:21`), also for non-JSON bodies (`_transport.py:570-574`); `TransportError` (`:36`), wrapping any `httpx.HTTPError` (`_transport.py:164-166`).
- `RequestRejectedError(message, *, status, code, retry_after, restriction)` for any non-2xx (`errors.py:86-114`; `_transport.py:420-426`); `RateLimitError` for 429 (`errors.py:138`; `_transport.py:406-410`).
- `SigningError`, `InsufficientAllowanceError` (`errors.py:176-180`). No automatic retry (`errors.py:97`).

**Logging and repr.**
- `_log_response` logs method, path, status and duration at DEBUG (`_transport.py:312-327`); `_log_failure` logs the httpx error at WARNING (`:330-345`). Headers and bodies are not logged.
- `ApiKeyCreds` repr is redacted (`api_key.py:18-19`), but **`model_dump()` returns key, secret and passphrase in clear** [intro].
- `BuilderApiKey`/`RelayerApiKey` reprs are redacted; the relayer one shows the address (`SDK/auth.py:13-44`).
- `SecureClient` has no `__repr__` (none in `clients/secure.py`); `LocalAccount` repr is only an object address [intro].

### A6. Chain ids, hosts and env vars

`PRODUCTION` is the only environment (`SDK/environments.py:78-112`):
- Chain `chain_id=137` (`:81`). Contracts: pUSD `0xC011a7E1…2DFB` (`:91`), standard exchange `0xE1111800…996B` (`:96`), neg-risk exchange `0xe2222d27…0F59` (`:97`).
- CLOB `https://clob.polymarket.com` (`:101`); WS `wss://ws-subscriptions-clob.polymarket.com/ws/market` and `/ws/user` (`:102-103`); relayer `https://relayer-v2.polymarket.com` (`:104`); Gamma `https://gamma-api.polymarket.com` (`:105`); data API `https://data-api.polymarket.com` (`:106`); RFQ, RTDS, sports (`:107-109`); RPC `https://polygon.drpc.org` (`:110`).
- pUSD has 6 decimals (`SDK/_internal/actions/orders/math.py:3`).

**Env vars: none.** A grep for `os.environ|getenv` in `SDK/` finds nothing, and `.env` is not loaded at runtime (`PMC/README.md:184`).

---

## B. Nautilus rc10 Polymarket adapter

### B1. Instrument id and BinaryOption

**Instrument id.** Symbol `format!("{condition_id}-{token_id}")` (`NT/src/http/parse.rs:168`), venue `POLYMARKET` (`NT/src/common/consts.rs:26-29`): `0x<64 hex>-<decimal uint256>.POLYMARKET`, validated in `NT/src/providers.rs:562-576`. For `v2` markets the token id comes from `positionIds` (`DOC:19-22`). Each market gives 2 instruments, one per outcome (`parse.rs:119-200`); exactly 2 distinct outcome ids and labels are required (`NT/src/common/parse.rs:71-99`).

**`create_instrument_from_def`** (`NT/src/http/parse.rs:439-500`) builds `BinaryOption`:

| Field | Value | Line (parse.rs unless noted) |
|---|---|---|
| `raw_symbol` | token id | `:447` |
| `asset_class` | `Alternative` | `:479` |
| `currency` | **`pUSD`** (6 decimals, crypto; `PUSD="pUSD"`) | `:448`, `:695-703`; `consts.rs:39` |
| `price_precision` | 4 (`POLYMARKET_PRICE_PRECISION`) | `:483`; `consts.rs:46` |
| `price_increment` | tick (`orderPriceMinTickSize`, default `0.001`) | `:466-467`, `:142-144`, `:47` |
| `min_price` / `max_price` | `tick` / `1 - tick` | `:466`, `:566-582` |
| `size_precision` / `size_increment` | 6 / `0.000001` | `:485`, `:450` |
| `min_quantity` | **None** (`orderMinSize` and the $1 market minimum cannot share one field) | `:469-472` |
| `activation_ns` / `expiration_ns` | `startDate` / `endDate`, or 0 | `:452-461` |
| `outcome`, `description`, `event_id` | outcome label, question, Gamma parent event | `:489`, `:490`, `:488` |

- `info` holds `market_version`, the raw `gamma_market` JSON, `event_id`, `neg_risk`, `min_order_size`, `fee_schedule`, `game_id` and more (`:584-690`; `DOC:1648-1660`).
- **Fees.** rc10 `BinaryOption` has no maker or taker fee fields (`MODEL:49-101`). The taker fee comes from `info.fee_schedule`: `shares*rate*(p*(1-p))^exponent`; a missing or zero rate gives 0 (`DOC:1705-1720`).

### B2. Configs, mandatory fields, env fallback, repr

**`PolymarketExecutionClientConfig(...)`** (`PYI:271-292`; Rust `NT/src/config.rs:676-706`). Defaults: `account_id="POLYMARKET-001"` (`:677`), `signature_type=Eoa` (`:689`), `signer_type=Owner` (`:692`), `http_timeout_secs=60`, `max_retries=3` (`:700-706`). Mandatory at construction (`NT/src/execution/mod.rs:138-160`): `private_key`, `api_key`, `api_secret`, `passphrase`, plus `funder` for types 1-3; otherwise "failed to resolve Polymarket credentials" [intro].

**Env fallback: yes, and silent.**
- `Secrets::resolve` (`NT/src/common/credential.rs:344-391`): each `None` field reads `POLYMARKET_PK`, `POLYMARKET_API_KEY`, `POLYMARKET_API_SECRET`, `POLYMARKET_PASSPHRASE` or `POLYMARKET_FUNDER` (`:36-40`). An explicit blank value is an error, never a fallback (`:395-420`; `DOC:787-790`).
- [intro] An exec `LiveNode` build with an empty config **succeeded with dummy `POLYMARKET_*` env vars** and failed without them.
- The data config's `api_key`/`api_secret`/`passphrase` (PolyBolt reference prices only) fall back to env only when all three are set; a partial set is ignored with a warning (`config.rs:382-389,605-648`; `DOC:353-354`).

**repr/str** [intro]:
```
PolymarketExecutionClientConfig { account_id: "POLYMARKET-001", private_key: Some(<redacted>), api_key: Some(<redacted>),
  api_secret: Some(<redacted>), passphrase: Some(<redacted>), funder: Some("0x2222…2222"), signature_type: Poly1271, ...}
```
**The funder is shown in clear**; the data config redacts its keys and `proxy_url`. The Python objects expose no `private_key` or `api_key` attribute (`PYI:240-270`; [intro]). Internally, the `Secrets` Debug truncates the funder (`credential.rs:322-339`) and the debug log masks the api key (`:375-379`).

### B3. Signature types and signer type

- `PolymarketSignatureType` is `#[repr(u8)]`, serialized as an int: `Eoa=0`, `PolyProxy=1`, `PolyGnosisSafe=2`, `Poly1271=3` (Deposit Wallet / ERC-1271) (`NT/src/common/enums.rs:75-82`; `PYI:516-521`). [intro] `int(member)` gives 0-3; the enum class is not iterable (`TypeError`).
- `PolymarketSignerType`: `Owner`, `Session` (`enums.rs:42-45`; `PYI:523-525`; [intro] ints 0 and 1). Session mode requires explicit credentials and a funder (`DOC:482,789-790`).
- L2 credentials always authenticate the **signer**; for Poly1271 the Deposit Wallet is only the `funder` (`DOC:353,790-791`).

### B4. Data client: connect, endpoints, WS, provider options, build I/O

**`connect_client`** (`NT/src/data/lifecycle.rs:428-506`), in order:
1. `bootstrap_instruments` → `provider.initialize` (`NT/src/data/instruments.rs:1231-1249`; `NT/src/providers.rs:234-281`).
2. Market WS opened at connect **only if `subscribe_new_markets`** (`lifecycle.rs:468-477`); otherwise per-token on subscribe commands.
3. PolyBolt connects only with retained subscriptions (`:490-491`).
4. Refresh every `update_instruments_interval_mins`, default 60 (`instruments.rs:1251-1300`).

**Provider HTTP**, all Gamma unless noted (`NT/src/http/gamma.rs`):

| Scope | Request | Source |
|---|---|---|
| `load_all` / filter-less | `GET /markets/keyset`, active non-closed | `:230-243,636-640` |
| `filters` | `/markets/keyset` with the filter map | `providers.rs:459-461` |
| `market_slugs` | `GET /markets?slug=` | `:668-682` |
| `event_slugs` | `GET /events?slug=` | `:258-264` |
| `load_ids` | markets by `condition_ids`, batches of 100 | `providers.rs:1051-1090`; `consts.rs:88` |
| `series_ids` | events by series | `providers.rs:466-471` |
| no scope | nothing loaded, warning logged | `providers.rs:237-243` |
| book snapshot | CLOB `GET /book?token_id=` | `NT/src/http/clob.rs:689-691,743-753` |

**`PolymarketInstrumentProviderConfig`** (`config.rs:205-229`; `PYI:314-346`): `load_all=False`, `load_ids`, `filters`, `event_slugs`, `market_slugs`, `event_slug_builder`, `series_ids`, `log_warnings=True`, and `use_gamma_markets` ("no behavioral effect", `config.rs:224-228`). Use the same config on both clients; `load_ids` is the **only reconciliation scope** (`DOC:3363-3375`).

**WebSocket.**
- URLs (`NT/src/common/urls.rs`): market `wss://ws-subscriptions-clob.polymarket.com/ws/market` (`:20`), user `.../ws/user` (`:21`), PolyBolt `wss://ws-live-v2.polymarket.com/ws` (`:25`). Text heartbeat `"PING"` (`NT/src/websocket/client.rs:56`).
- Subscribe (`NT/src/websocket/handler.rs:188-202`; `NT/src/websocket/messages.rs:672-708`): first on a session `{"assets_ids":[<token ids>],"type":"market","initial_dump":true}`; later `{"assets_ids":[...],"operation":"subscribe","initial_dump":true}`; unsubscribe `{"assets_ids":[...],"operation":"unsubscribe"}`. `"custom_feature_enabled":true` only with `subscribe_new_markets` (`messages.rs:683-684`).
- User channel: `{"auth":{"apiKey":..,"secret":..,"passphrase":..},"type":"user"}` (`handler.rs:379-386`; `messages.rs:665-670,710-719`).

**`LiveNode.builder(...).add_data_client(None, PolymarketDataClientFactory(), cfg).build()` does no network I/O** [intro]: with data and exec clients and every `base_url_*` on a local listening socket, `build()` took 0.028 s with **0 connections** during and 2 s after. I/O starts at connect (data `lifecycle.rs:428`; exec `NT/src/execution/lifecycle.rs:1046`). Builder API: `LiveNode.builder(name, trader_id, environment)`, `.add_data_client(name|None, factory, config)`, `.add_exec_client(...)` (`.venv/.../nautilus_trader/live/__init__.pyi:1135,1194-1211`).

### B5. Execution client

**Order types.** Only `MARKET` and `LIMIT` (`NT/src/execution/orders.rs:73`); others are **denied** (`orders.rs:717-726`).

**LIMIT** (`NT/src/execution/order_builder.rs:289-351`): `reduce_only` denied (`:290-294`); quote-quantity SELL denied (`:302-304`); TIF `GTC→GTC`, `GTD→GTD`, `FOK→FOK`, `IOC→FAK`, others denied (`NT/src/common/enums.rs:341-353`); `post_only` only with GTC/GTD (`:328-332`); a base-sized FAK/FOK BUY whose 2-decimal notional truncates to 0 is denied (`:334-348`).

**MARKET** (`order_builder.rs:400-437`): BUY **requires `quote_quantity=True`** (amount in pUSD, `:413-421`); SELL uses base quantity in shares (`:423-426`); TIF FOK or IOC (`enums.rs:356-362`).

**GTD** expiry must be ≥180 s out (`order_builder.rs:59,374-397`); the venue expires orders 60 s early (`DOC:945-952`).

**Price check** before signing: in `[tick, 1-tick]` and on the grid (`order_builder.rs:508-530`), tick from `instrument.price_increment` (`orders.rs:739-744`).

**Minimum size.** Submit does not check it (`min_quantity` unset), so the venue rejects (`DOC:965-973`); modify checks `info.min_order_size` (`orders.rs:885-892,1547-1565`). Venue minimums: ~5 shares plus a **$1 marketable BUY minimum** (`DOC:967-969`; `NTD/gamma_market.json:29`).

**Rejects.** Local validation emits `OrderDenied` (`orders.rs:724,734,742`). Venue replies are classified `Accepted | Rejected | Unknown` (`NT/src/execution/submitter.rs:100-105,681-698`). `Rejected` → `OrderRejected` with a post-only-crossing flag (`NT/src/execution/responses.rs:215`), e.g. "FOK order unfilled" (`:1085`). `Unknown` → `UnknownSubmitError`, left to reconciliation (`submitter.rs:282-318`; `DOC:1223`). Modify is cancel-replace (`DOC:984`).

**Connect** (`NT/src/execution/lifecycle.rs:1046-1152`): `GET /version` must return 2 (`:80,1080-1092`); load the wallet's instruments (`:1097-1116`; `DOC:3381-3390`); start the user WS (`:1121`); refresh the account (`:1132`); start the heartbeat (`:1134`).

**Reconciliation.** Report generation is gated on settlement (`NT/src/execution/mod.rs:567-637`). Sources: CLOB `/data/orders`, `/data/trades` (`clob.rs:61-62`) and data API `GET /v2/positions` (`NT/src/http/data_api.rs:45`). OMS `Netting` (`mod.rs:376`).

**Account.** **`AccountType::Cash`**, base currency **pUSD** (`mod.rs:225-231`; `Currency::pUSD()` `reports.rs:1828-1830`; [intro] `pUSD 6 CRYPTO`). Balance from `GET /balance-allowance` for `COLLATERAL` plus the signature type; on confirmed fills `/balance-allowance/update` is called first (`NT/src/execution/reports.rs:1832-1888`; `clob.rs:64-65`). Docs advise 30 s for both the disconnection timeout and the post-stop delay (`DOC:836-838`).

### B6. `PolymarketDataLoader.query_*` and the public REST endpoints

The `query_*` methods are `@staticmethod`s (`PYI:365-400`; `NT/src/python/loader.rs:70-241`). Each **returns an awaitable** (`future_into_py`) resolving to plain **JSON dicts/lists** from `json.loads(..., parse_float=Decimal)` (`loader.rs:626-636`), not Nautilus objects.

| Method | Endpoint (Rust HTTP) | Source |
|---|---|---|
| `query_market_by_slug(slug, base_url_gamma=None, timeout_secs=10)` | Gamma `GET /markets/slug/{slug}` | `loader.rs:75-88,427-438`; `gamma.rs:252-253` |
| `query_market_details(condition_id, base_url_http=None, ...)` | CLOB `GET /markets/{condition_id}` | `loader.rs:93-109`; `clob.rs:756-765` |
| `query_event_by_slug(slug, ...)` | Gamma `GET /events?slug=` | `loader.rs:114-127,440-451`; `gamma.rs:258-264` |
| `query_markets(filters=None, ...)` / `query_events(...)` | Gamma `/markets/keyset` / `/events/keyset` | `loader.rs:132-171`; `gamma.rs:230-243,280-285,884-889` |
| `query_tags(...)` | Gamma `GET /tags` | `loader.rs:176-186`; `gamma.rs:290-291` |
| `query_search(query, events_status, events_tag, sort, ascending, limit_per_type, page, keep_closed_markets: bool, base_url_gamma, timeout_secs)` | Gamma `GET /public-search` → `{markets?, events?}` | `loader.rs:189-241`; `gamma.rs:295-296`; `NT/src/http/models.rs:549-556`; `NT/src/http/query.rs:678-699` |

**Doubling.** Not possible with httpx: the HTTP clients are Rust (`loader.rs:405-425`). Alternatives: (a) monkeypatch the class attribute ([intro] `PolymarketDataLoader.query_search = staticmethod(...)` works); (b) a local fake server via `base_url_*`; (c) a BroTrading port in front.

For a `markets polymarket <query>` command, the SDK equivalent is `PublicClient.search(q=..., keep_closed_markets: int|None, page_size=10) -> Paginator[SearchResults]` (`SDK/clients/public.py:1210-1262`; `SDK/_internal/actions/gamma.py:871-912`). `keep_closed_markets` is an **int** in the SDK, a **bool** in Nautilus (`loader.rs:212`). `SearchResults` has `events`, `tags`, `profiles`, with markets nested in events (`SDK/models/gamma/search.py:100-118`).

**Gamma market** (`/markets`, `/markets/keyset`, `/markets/slug/{slug}`; SDK `list_markets` uses `/markets/keyset`, `SDK/_internal/actions/gamma.py:663`; Rust model `NT/src/http/models.rs:197-404`). `outcomes`, `clobTokenIds`, `outcomePrices` are **JSON-encoded strings**; `positionIds` is a real array (v2). Example `NTD/gamma_market.json` (lines 3-5, 7, 13, 16-17, 28-29, 39-40, 49-50):
```json
{"question": "Bitcoin Up or Down - March 12, 5:20AM-5:25AM ET",
 "conditionId": "0x78443f961b9a65869dcb39359de9960165c7e5cbad0904eac7f29cd77872a63b",  <!-- secret-scan: allow identifiant de condition public d'un marché Polymarket -->
 "slug": "btc-updown-5m-1773307200", "endDate": "2026-03-12T09:25:00Z",
 "outcomes": "[\"Up\", \"Down\"]", "active": true, "closed": false,
 "orderPriceMinTickSize": 0.01, "orderMinSize": 5, "version": "v1",
 "clobTokenIds": "[\"104239898…173875\", \"71183960…013351\"]", "acceptingOrders": true, "negRisk": false}
```
V2: `"version": "v2", "positionIds": ["8592…944", "8592…945"]` (`NTD/gamma_market_protocol_v2.json:5-10`). SDK mapping: `orderMinSize→trading.minimum_order_size`, `orderPriceMinTickSize→trading.minimum_tick_size`, `negRisk→state.neg_risk` (`SDK/models/gamma/market.py:556,600-601`).

**Gamma search** (`GET /public-search?q=`, `NTD/search_response.json`): `events[]` (`:2`), each with `markets[]` (`:34`) holding the same fields — `conditionId` (`:38`), `orderPriceMinTickSize: 0.001` (`:64`), `clobTokenIds` (`:76`); `"pagination": {"hasMore": true, "totalResults": 46940}` (`:202-204`).

**CLOB book** (`GET /book?token_id=`; SDK `get_order_book(asset_id=)`, `SDK/clients/public.py:1298-1303`, `SDK/_internal/actions/clob.py:144-148`). Fields `market`, `asset_id`, `timestamp` (ms string), `hash`, `bids`/`asks` as lists of `{price:"0.48", size:"100.00"}` strings; live payloads also carry `min_order_size`, `tick_size`, `neg_risk`, `last_trade_price` (`SDK/models/clob/order_book.py:31-55`).
- **Ordering conflict:** the SDK documents bids ascending and **asks descending**, so best levels are `bids[-1]`/`asks[-1]` (`order_book.py:42-44`), matching the captured WS snapshot (`NTD/ws_book_snapshot_captured.json`, asks 0.99 down to 0.08). The synthetic REST fixture `NTD/clob_book_response.json:6-15` has **asks ascending** (0.51, 0.52, 0.53). Nautilus is unaffected: it inserts levels into an `OrderBook` (`clob.rs:793-808`).

**CLOB market** (`GET /markets/{condition_id}`; `NT/src/http/models.rs:639-680`), example `NTD/clob_market_response.json:2-46`:
```json
{"active": true, "closed": false, "accepting_orders": true, "minimum_order_size": 5, "minimum_tick_size": 0.01,
 "version": "v1", "condition_id": "0xcccc…cccc", "neg_risk": false,
 "tokens": [{"token_id": "1000…0001", "outcome": "T1", "price": 0.715, "winner": false}, …]}
```

**Other CLOB reads** (`SDK/_internal/actions/orders/market_data.py:54-124`): `GET /tick-size?token_id=` → `{"minimum_tick_size"}`; `GET /neg-risk?token_id=` → `{"neg_risk"}`; `GET /clob-markets/{condition_id}` → `{mts, nr, fd:{r,e}, t:[{t}]}`. The SDK accepts only ticks {0.1, 0.01, 0.005, 0.0025, 0.001, 0.0001} (`market_data.py:20-29,177-178`).

---

## C. Risks and gotchas

1. **Silent env pickup (Nautilus).** Exec credentials and funder fall back to `POLYMARKET_*` when a field is `None` (`credential.rs:344-391`); [intro] a build succeeds from env alone. PolyBolt does the same when all 3 vars are set (`config.rs:605-648`). Pass every field explicitly and scrub env in tests.
2. **`SecureClient.create` writes remotely:** `POST /auth/api-key` before any derive (`auth.py:132-140`), and a gasless deploy of a missing Deposit Wallet (`secure.py:3439-3457`). Never call it in unit tests; use the A4 doubles.
3. **Secret and identity exposure:** funder in clear in the Nautilus config repr [intro]; `ApiKeyCreds.model_dump()` reveals secrets [intro]; the Nautilus create-key bin prints secrets (`create_api_key.rs:44-46`).
4. **Wallet model.** Deposit Wallets (type 3) are used for accounts deployed on or after **May 4, 2026** (`DOC:157`). Direct EOA trading (type 0, the Nautilus default) needs an **allowlisted EOA** (`DOC:151,157-158`). Types 1-3 need a funder distinct from the signer (`mod.rs:279-310`).
5. **Prices and ticks.** Prices must be in `[tick, 1-tick]` on the grid (`order_builder.rs:508-530`). Ticks **change dynamically** (`tick_size_change`); the book is dropped and re-snapshotted (`DOC:1373-1395`). Read `instrument.price_increment`, do not cache the tick. Gamma default tick 0.001 (`parse.rs:47`).
6. **Sizes.** The ~5-share and $1 marketable BUY minimums are enforced only by the venue (`DOC:965-973`; `parse.rs:469-472`). Market BUYs are quote-sized in pUSD (`order_builder.rs:413-421`). FAK/FOK maker amounts allow 2 decimals (`DOC:1305-1310`).
7. **Collateral.** pUSD (`0xC011…2DFB`), **6 decimals**, **Polygon chain 137** (`SDK/environments.py:81,91`; `math.py:3`; `parse.rs:697`; `DOC:129-139`). An unfunded wallet gets "not enough balance or allowance" (`DOC:170-171`).
8. **Neg-risk** markets sign against the Neg Risk CTF Exchange `0xe222…0F59` (`DOC:27-31`; `SDK/environments.py:97`); both exchanges need approvals (`approvals.py:253-262`).
9. **Protocols.** Only `v1`/`v2`; missing or unknown versions are skipped (`NT/src/common/parse.rs:46-54`; `DOC:14-23`). **Combo** execution is rejected (`parse.rs:56-69`; `DOC:36`). CLOB service must be version 2 (`execution/lifecycle.rs:80`).
10. **SDK `Market` is binary-only:** raises on more than 2 outcomes (`SDK/models/gamma/market.py:534-536`); `Event.markets` silently drops non-binary markets (`SDK/models/gamma/event.py:444-448,475-478`).
11. **Book array order differs between sources** (B6). Sort levels explicitly.
12. **Nautilus builder code is hard-coded** (`0x4f2c…9e63`) with zero fee, not configurable (`consts.rs:36-37`; `order_builder.rs:481`; `DOC:1750-1753`).
13. **Fees** come from `info.fee_schedule`, not instrument fields (`MODEL:49-101`; `DOC:1705-1720`). The docs announce changed DeFi taker fee coefficients and rebate tiers scheduled for 2026-11-20 23:59 UTC (`DOC:1722-1725`); stale metadata misprices quote-sized buys.
14. **Testability.** Nautilus HTTP is Rust, not doubleable with httpx (B6). SDK doubles rely on private APIs (`_ctx`, `_create`, `create_environment`) that 0.x minor releases may break (`PMC/README.md:75-82`).
15. **Approvals.** The indexed `/v2/approvals` read can lag (`secure.py:2801-2806`). The relayer requires unlimited ExchangeV3 approvals and rejects bounded ones with HTTP 400 (`DOC:204-212`).
16. **Reconciliation scope.** Share one `load_ids` across data and exec clients (`DOC:3363-3375`). Exec connect loads the wallet's order and position instruments, and startup fails if any stay missing (`DOC:3381-3392`).
