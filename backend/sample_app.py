from backend.logger import logger
import random
import asyncio
from datetime import datetime

# ── Data pools ────────────────────────────────────────────────────────────────
USERS = [
    {"user_id": "USR-1001", "email": "alice@company.com",  "role": "admin"},
    {"user_id": "USR-1002", "email": "bob@company.com",    "role": "user"},
    {"user_id": "USR-1003", "email": "carol@company.com",  "role": "user"},
    {"user_id": "USR-1004", "email": "david@company.com",  "role": "manager"},
    {"user_id": "USR-1005", "email": "eve@company.com",    "role": "user"},
]
PRODUCTS  = ["Laptop", "Phone", "Monitor", "Keyboard", "Mouse", "Headphones"]
SERVERS   = ["server-us-1", "server-eu-2", "server-asia-3", "server-us-west"]
ENDPOINTS = ["/api/users", "/api/products", "/api/orders", "/api/payments",
             "/api/auth/login", "/api/auth/logout", "/api/reports", "/api/sync"]
METHODS   = ["GET", "POST", "PUT", "DELETE"]
DB_TABLES = ["users", "orders", "products", "payments", "sessions"]
SERVICES  = ["auth-service", "payment-service", "inventory-service",
             "notification-service", "report-service"]


def _user():    return random.choice(USERS)
def _req_id():  return f"REQ-{random.randint(100000, 999999)}"
def _txn_id():  return f"TXN-{random.randint(1000, 9999)}"
def _latency(lo=10, hi=800): return random.randint(lo, hi)


# ── HTTP request simulation ───────────────────────────────────────────────────
def simulate_http_request():
    user     = _user()
    req_id   = _req_id()
    method   = random.choice(METHODS)
    endpoint = random.choice(ENDPOINTS)
    duration = _latency()

    status_code = random.choices(
        [200, 201, 400, 401, 403, 404, 422, 429, 500, 502, 503],
        weights=[50, 10, 8, 6, 4, 8, 4, 3, 4, 2, 1], k=1
    )[0]

    logger.info(
        f"→ {method} {endpoint} | status={status_code} | duration={duration}ms | "
        f"user_id={user['user_id']} | email={user['email']} | request_id={req_id}"
    )

    if status_code == 200:
        logger.info(f"✓ {method} {endpoint} completed | status=200 | duration={duration}ms | request_id={req_id}")
    elif status_code == 201:
        logger.info(f"✓ Resource created at {endpoint} | status=201 | user_id={user['user_id']} | request_id={req_id}")
    elif status_code == 400:
        reasons = ["Missing required field: email", "Invalid date format in request body",
                   "Field 'amount' must be a positive number", "Malformed JSON in request body"]
        logger.warning(f"✗ Bad Request {endpoint} | status=400 | reason={random.choice(reasons)} | user_id={user['user_id']} | request_id={req_id}")
    elif status_code == 401:
        reasons = ["Token expired", "Invalid JWT signature", "Missing Authorization header"]
        logger.warning(f"✗ Unauthorized {endpoint} | status=401 | reason={random.choice(reasons)} | email={user['email']} | request_id={req_id}")
    elif status_code == 403:
        logger.warning(f"✗ Forbidden {endpoint} | status=403 | user_id={user['user_id']} | role={user['role']} | reason=Insufficient permissions | request_id={req_id}")
    elif status_code == 404:
        logger.warning(f"✗ Not Found {endpoint}/{random.randint(1000,9999)} | status=404 | user_id={user['user_id']} | request_id={req_id}")
    elif status_code == 422:
        logger.warning(f"✗ Unprocessable Entity {endpoint} | status=422 | reason=Validation failed on input schema | user_id={user['user_id']} | request_id={req_id}")
    elif status_code == 429:
        logger.warning(f"✗ Rate limit exceeded {endpoint} | status=429 | user_id={user['user_id']} | retry_after=30s | request_id={req_id}")
    elif status_code == 500:
        try:
            raise RuntimeError(f"Unhandled exception in handler for {endpoint}")
        except RuntimeError as e:
            logger.error(f"✗ Internal Server Error {endpoint} | status=500 | error={str(e)} | user_id={user['user_id']} | request_id={req_id}", exc_info=True)
    elif status_code == 502:
        logger.error(f"✗ Bad Gateway {endpoint} | status=502 | upstream={random.choice(SERVICES)} | reason=Upstream returned invalid response | request_id={req_id}")
    elif status_code == 503:
        logger.error(f"✗ Service Unavailable {endpoint} | status=503 | reason=Service temporarily overloaded | request_id={req_id}")


# ── Auth flows ────────────────────────────────────────────────────────────────
def simulate_auth():
    user   = _user()
    req_id = _req_id()
    scenario = random.choices(
        ["login_ok", "login_fail", "token_expired", "logout", "token_refresh"],
        weights=[40, 15, 20, 15, 10], k=1
    )[0]

    if scenario == "login_ok":
        logger.info(f"✓ Login successful | user_id={user['user_id']} | email={user['email']} | role={user['role']} | request_id={req_id}")
    elif scenario == "login_fail":
        try:
            raise ValueError(f"Authentication failed for {user['email']}: invalid password")
        except ValueError as e:
            logger.error(f"✗ Login failed | email={user['email']} | reason={str(e)} | request_id={req_id}", exc_info=True)
    elif scenario == "token_expired":
        logger.warning(f"✗ Token validation failed | status=401 | user_id={user['user_id']} | reason=JWT token expired | request_id={req_id}")
    elif scenario == "logout":
        logger.info(f"✓ Logout | user_id={user['user_id']} | email={user['email']} | request_id={req_id}")
    elif scenario == "token_refresh":
        if random.random() > 0.2:
            logger.info(f"✓ Token refreshed | user_id={user['user_id']} | request_id={req_id}")
        else:
            logger.warning(f"✗ Token refresh failed | status=401 | user_id={user['user_id']} | reason=Refresh token revoked | request_id={req_id}")


# ── Database operations ───────────────────────────────────────────────────────
def simulate_db_operation():
    user    = _user()
    req_id  = _req_id()
    table   = random.choice(DB_TABLES)
    op      = random.choice(["SELECT", "INSERT", "UPDATE", "DELETE"])
    latency = _latency(5, 2000)

    scenario = random.choices(
        ["ok", "slow", "not_found", "constraint", "connection_error"],
        weights=[55, 20, 10, 8, 7], k=1
    )[0]

    if scenario == "ok":
        logger.info(f"✓ DB {op} {table} | rows={random.randint(1,500)} | duration={latency}ms | user_id={user['user_id']} | request_id={req_id}")
    elif scenario == "slow":
        logger.warning(f"⚠ Slow query | DB {op} {table} | duration={latency}ms | threshold=1000ms | user_id={user['user_id']} | request_id={req_id}")
    elif scenario == "not_found":
        logger.warning(f"✗ DB {op} {table} | status=404 | record_id={random.randint(1000,9999)} | reason=Record not found | user_id={user['user_id']} | request_id={req_id}")
    elif scenario == "constraint":
        try:
            raise Exception(f"UNIQUE constraint failed: {table}.email")
        except Exception as e:
            logger.error(f"✗ DB {op} {table} | status=400 | error={str(e)} | user_id={user['user_id']} | request_id={req_id}", exc_info=True)
    elif scenario == "connection_error":
        try:
            raise ConnectionError("DB connection pool exhausted — max 20 connections reached")
        except ConnectionError as e:
            logger.error(f"✗ DB connection failed | status=500 | error={str(e)} | request_id={req_id}", exc_info=True)


# ── BUG 1: Payment — wrong tax multiplier ─────────────────────────────────────
# Root cause : `amount * 20` should be `amount * 0.2`
# Effect     : total always exceeds $5000 for amounts > ~238, raises ValueError
# Fix        : change `amount * 20` → `amount * 0.2`
# After fix  : tax is 20%, total is reasonable, no error raised
def simulate_payment():
    user   = _user()
    req_id = _req_id()
    txn_id = _txn_id()
    amount = round(random.uniform(10, 500), 2)

    scenario = random.choices(
        ["ok", "declined", "fraud", "invalid_amount"],
        weights=[50, 20, 8, 22], k=1
    )[0]

    logger.info(f"→ POST /api/payments | amount=${amount} | user_id={user['user_id']} | txn_id={txn_id} | request_id={req_id}")

    if scenario == "ok":
        tax   = round(amount * 0.2, 2)
        total = round(amount + tax, 2)
        logger.info(f"✓ Payment processed | status=200 | txn_id={txn_id} | amount=${amount} | tax=${tax} | total=${total} | user_id={user['user_id']} | request_id={req_id}")

    elif scenario == "declined":
        logger.warning(f"✗ Payment declined | status=402 | txn_id={txn_id} | amount=${amount} | reason=Insufficient funds | user_id={user['user_id']} | request_id={req_id}")

    elif scenario == "fraud":
        logger.warning(f"✗ Payment blocked | status=403 | txn_id={txn_id} | amount=${amount} | reason=Fraud detection triggered | user_id={user['user_id']} | request_id={req_id}")

    elif scenario == "invalid_amount":
        try:
            tax       = amount * 20          # BUG: should be 0.2 (20% tax), not 20x
            total     = amount + tax
            if total > 5000:
                raise ValueError(f"Calculated total ${round(total,2)} exceeds limit $5000")
            logger.info(f"✓ Payment processed | txn_id={txn_id} | total=${round(total,2)} | request_id={req_id}")
        except ValueError as e:
            logger.error(
                f"✗ Payment calculation error | status=500 | txn_id={txn_id} | "
                f"error={str(e)} | user_id={user['user_id']} | request_id={req_id}",
                exc_info=True
            )


# ── BUG 2: Product report — division by zero ──────────────────────────────────
# Root cause : `inventory = 0` hardcoded, then `sold_today / inventory` → ZeroDivisionError
# Fix        : change `inventory = 0` → `inventory = random.randint(1, 200)`
# After fix  : inventory is always > 0, no division error
def simulate_product_operation():
    product = random.choice(PRODUCTS)
    req_id  = _req_id()

    scenario = random.choices(
        ["ok", "zero_inventory", "not_found"],
        weights=[55, 35, 10], k=1
    )[0]

    if scenario == "ok":
        inventory  = random.randint(1, 200)
        sold_today = random.randint(0, inventory)
        ratio      = round(sold_today / inventory, 2)
        logger.info(f"✓ GET /api/products | status=200 | product={product} | inventory={inventory} | sold_today={sold_today} | sell_ratio={ratio} | request_id={req_id}")

    elif scenario == "zero_inventory":
        try:
            inventory  = 0                        # BUG: hardcoded zero causes ZeroDivisionError
            sold_today = random.randint(1, 50)
            ratio      = sold_today / inventory   # raises ZeroDivisionError
            logger.info(f"✓ Product ratio={ratio} | request_id={req_id}")
        except ZeroDivisionError as e:
            logger.error(
                f"✗ Product report failed | status=500 | product={product} | "
                f"error=ZeroDivisionError: {str(e)} | inventory=0 | request_id={req_id}",
                exc_info=True
            )

    elif scenario == "not_found":
        logger.warning(f"✗ GET /api/products/{product} | status=404 | reason=Product not found | request_id={req_id}")


# ── BUG 3: Server health — NoneType comparison ────────────────────────────────
# Root cause : `memory_usage = None`, then `memory_usage > 80` → TypeError
# Fix        : change `memory_usage = None` → `memory_usage = random.randint(20, 99)`
# After fix  : comparison works, no TypeError
def simulate_server_health():
    server    = random.choice(SERVERS)
    req_id    = _req_id()
    cpu_usage = random.randint(10, 99)

    scenario = random.choices(["ok", "none_bug"], weights=[60, 40], k=1)[0]

    if scenario == "ok":
        memory_usage = random.randint(20, 99)
        disk         = random.randint(10, 95)
        if cpu_usage > 90 or memory_usage > 90:
            logger.error(f"✗ Server critical | server={server} | cpu={cpu_usage}% | memory={memory_usage}% | disk={disk}% | request_id={req_id}")
        elif cpu_usage > 75 or memory_usage > 80:
            logger.warning(f"⚠ Server high load | server={server} | cpu={cpu_usage}% | memory={memory_usage}% | disk={disk}% | request_id={req_id}")
        else:
            logger.info(f"✓ Server healthy | server={server} | cpu={cpu_usage}% | memory={memory_usage}% | disk={disk}% | request_id={req_id}")

    elif scenario == "none_bug":
        try:
            memory_usage = None               # BUG: should be random.randint(20, 99)
            disk         = random.randint(10, 95)
            if memory_usage > 80:             # TypeError: '>' not supported between NoneType and int
                status = "critical"
            else:
                status = "healthy"
            logger.info(f"✓ Server {server} | memory={memory_usage} | status={status} | request_id={req_id}")
        except TypeError as e:
            logger.error(
                f"✗ Server health check failed | server={server} | "
                f"error=TypeError: {str(e)} | memory_usage=None | request_id={req_id}",
                exc_info=True
            )


# ── User management ───────────────────────────────────────────────────────────
def simulate_user_operation():
    user   = _user()
    req_id = _req_id()
    scenario = random.choices(
        ["fetch_ok", "fetch_not_found", "update_ok", "update_invalid", "delete_ok", "permission_denied"],
        weights=[30, 15, 20, 15, 10, 10], k=1
    )[0]

    if scenario == "fetch_ok":
        logger.info(f"✓ GET /api/users | status=200 | records={random.randint(1,100)} | user_id={user['user_id']} | email={user['email']} | request_id={req_id}")
    elif scenario == "fetch_not_found":
        logger.warning(f"✗ GET /api/users/USR-{random.randint(9000,9999)} | status=404 | reason=User not found | request_id={req_id}")
    elif scenario == "update_ok":
        logger.info(f"✓ PUT /api/users/{user['user_id']} | status=200 | email={user['email']} | request_id={req_id}")
    elif scenario == "update_invalid":
        logger.warning(f"✗ PUT /api/users/{user['user_id']} | status=400 | reason=Invalid email format | email={user['email']} | request_id={req_id}")
    elif scenario == "delete_ok":
        logger.info(f"✓ DELETE /api/users/{user['user_id']} | status=200 | email={user['email']} | request_id={req_id}")
    elif scenario == "permission_denied":
        logger.warning(f"✗ DELETE /api/users/{user['user_id']} | status=403 | reason=Only admins can delete users | role={user['role']} | request_id={req_id}")


# ── Cache operations ──────────────────────────────────────────────────────────
def simulate_cache():
    user   = _user()
    req_id = _req_id()
    key    = f"cache:{random.choice(['user','product','session','report'])}:{random.randint(1,999)}"
    scenario = random.choices(["hit", "miss", "eviction", "error"], weights=[50, 30, 15, 5], k=1)[0]

    if scenario == "hit":
        logger.info(f"✓ Cache HIT | key={key} | user_id={user['user_id']} | request_id={req_id}")
    elif scenario == "miss":
        logger.info(f"Cache MISS | key={key} | user_id={user['user_id']} | request_id={req_id}")
    elif scenario == "eviction":
        logger.warning(f"⚠ Cache eviction | key={key} | reason=TTL expired | request_id={req_id}")
    elif scenario == "error":
        try:
            raise ConnectionError("Redis connection refused on port 6379")
        except ConnectionError as e:
            logger.error(f"✗ Cache error | key={key} | error={str(e)} | request_id={req_id}", exc_info=True)


# ── Background jobs ───────────────────────────────────────────────────────────
def simulate_background_job():
    job_id = f"JOB-{random.randint(100, 999)}"
    job    = random.choice(["report_generation", "data_sync", "email_dispatch", "cleanup_sessions", "inventory_recount"])
    req_id = _req_id()
    scenario = random.choices(["ok", "partial", "failed", "timeout"], weights=[55, 20, 15, 10], k=1)[0]

    logger.info(f"▶ Job started | job_id={job_id} | job={job} | request_id={req_id}")

    if scenario == "ok":
        logger.info(f"✓ Job completed | job_id={job_id} | job={job} | items_processed={random.randint(10,500)} | duration={_latency(200,5000)}ms | request_id={req_id}")
    elif scenario == "partial":
        logger.warning(f"⚠ Job partial success | job_id={job_id} | job={job} | total={random.randint(100,500)} | failed={random.randint(1,20)} | request_id={req_id}")
    elif scenario == "failed":
        try:
            raise RuntimeError(f"Job {job} failed: upstream service unavailable")
        except RuntimeError as e:
            logger.error(f"✗ Job failed | job_id={job_id} | job={job} | error={str(e)} | status=500 | request_id={req_id}", exc_info=True)
    elif scenario == "timeout":
        logger.error(f"✗ Job timeout | job_id={job_id} | job={job} | status=504 | reason=Exceeded max runtime of 300s | request_id={req_id}")


# ── External service calls ────────────────────────────────────────────────────
def simulate_external_service():
    service = random.choice(SERVICES)
    req_id  = _req_id()
    latency = _latency(50, 3000)
    scenario = random.choices(["ok", "slow", "circuit_open", "bad_response"], weights=[55, 15, 15, 15], k=1)[0]

    if scenario == "ok":
        logger.info(f"✓ External call {service} | status=200 | duration={latency}ms | request_id={req_id}")
    elif scenario == "slow":
        logger.warning(f"⚠ Slow external call {service} | status=200 | duration={latency}ms | threshold=1000ms | request_id={req_id}")
    elif scenario == "circuit_open":
        logger.error(f"✗ Circuit breaker OPEN | service={service} | status=503 | reason=Too many failures, circuit open for 60s | request_id={req_id}")
    elif scenario == "bad_response":
        try:
            raise ValueError(f"{service} returned malformed JSON response")
        except ValueError as e:
            logger.error(f"✗ External call failed | service={service} | status=502 | error={str(e)} | request_id={req_id}", exc_info=True)


# ── Main loop ─────────────────────────────────────────────────────────────────
async def run_continuous_operations():
    operations = [
        ("http_request",      simulate_http_request),
        ("auth",              simulate_auth),
        ("db_operation",      simulate_db_operation),
        ("payment",           simulate_payment),
        ("user_operation",    simulate_user_operation),
        ("server_health",     simulate_server_health),
        ("cache",             simulate_cache),
        ("background_job",    simulate_background_job),
        ("product_operation", simulate_product_operation),
        ("external_service",  simulate_external_service),
    ]
    weights = [25, 10, 20, 12, 10, 8, 8, 5, 5, 3]

    while True:
        name, func = random.choices(operations, weights=weights, k=1)[0]
        try:
            func()
        except Exception:
            pass
        await asyncio.sleep(random.uniform(0.5, 2.0))


def init_app():
    logger.info(f"🚀 Application initialized - {datetime.now().isoformat()}")
