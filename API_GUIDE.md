# AI Log Analyzer - API Endpoints Guide

## 🚀 Quick Start

### 1. Start the Server
```bash
cd C:\Users\Shyvanshu.Mehra\AI-Training\ai-log-analyzer
uvicorn backend.main:app --reload
```

Server runs on: `http://127.0.0.1:8000`

---

## 📊 Available Endpoints

### Home Endpoint
```
GET http://localhost:8000/
```
Returns list of all available endpoints.

---

### 1. Run Single Cycle
```
GET http://localhost:8000/api/run-single-cycle
```
Executes one complete cycle of all 6 operations once.

**Operations in cycle:**
1. ✓ fetch_user_data - Fetches random user
2. ✓ validate_user_email - Email validation (30% error chance) - **ERROR TYPE 1: Validation Error**
3. ✓ process_transaction - Transaction processing (25% error chance) - **ERROR TYPE 2: Runtime Error**
4. ✓ calculate_user_metrics - User engagement metrics
5. ✓ generate_report - Summary report
6. ✓ cleanup_old_data - Data cleanup

**Response Example:**
```json
{
  "timestamp": 1712345678.123,
  "operations": [
    {"operation": "fetch_user_data", "status": "success"},
    {"operation": "validate_user_email", "status": "success"},
    {"operation": "process_transaction", "status": "error", "message": "..."},
    ...
  ]
}
```

---

### 2. Start Continuous Simulation
```
GET http://localhost:8000/api/run-continuous
```
Starts background continuous simulation that runs cycles every 5 seconds.

**Response:**
```json
{
  "status": "started",
  "message": "Continuous simulation started",
  "check_logs_at": "/api/logs or ws://localhost:8000/ws/logs"
}
```

---

### 3. Stop Simulation
```
GET http://localhost:8000/api/stop-simulation
```
Stops the background continuous simulation.

---

### 4. Get Recent Logs (API)
```
GET http://localhost:8000/api/logs?count=50
```
Returns recent logs (default 50, can be customized with `count` parameter).

**Response:**
```json
{
  "total_logs": 2458,
  "recent_logs_count": 50,
  "logs": [
    "2024-04-04T10:23:45.123Z - INFO - ✓ User data fetched...",
    ...
  ]
}
```

---

### 5. Get All Logs
```
GET http://localhost:8000/api/logs/all
```
Returns all logs generated so far.

---

### 6. Clear All Logs
```
GET http://localhost:8000/api/logs/clear
```
Clears all logs from memory.

---

### 7. WebSocket Real-Time Logs
```
ws://localhost:8000/ws/logs
```
Real-time log streaming via WebSocket.

**To test in browser console:**
```javascript
const ws = new WebSocket('ws://localhost:8000/ws/logs');
ws.onmessage = (event) => console.log(JSON.parse(event.data));
```

---

## 🧬 Functions Overview

### 6 Main Functions:

#### 1. **fetch_user_data()** ✓
- Fetches random user from mock database
- Real-time data (randomly selected from 5 users)
- Always succeeds
- Logged data includes user name, ID

#### 2. **validate_user_email()** 🔴 ERROR TYPE 1 (Validation)
- Validates email format
- **30% failure rate**
- Error: `ValueError - Email validation failed`
- Realistic validation error scenario

#### 3. **process_transaction()** 🔴 ERROR TYPE 2 (Runtime)
- Processes financial transactions
- **25% failure rate**
- Error: `TypeError - Insufficient balance`
- Realistic runtime/insufficient funds error

#### 4. **calculate_user_metrics()**  ✓
- Calculates engagement score (30-100)
- Activity count (1-50)
- Determines active/inactive status
- Returns structured metrics

#### 5. **generate_report()** ✓
- Creates summary report with timestamp
- Includes total users and transactions
- Unique report ID generation
- Always succeeds

#### 6. **cleanup_old_data()** ✓
- Simulates data cleanup
- Random cleanup count (5-15 records)
- Calculates freed space
- Always succeeds

---

## 📝 Log Format

Each log entry contains:
```json
{
  "timestamp": "2024-04-04T10:23:45.123456Z",
  "level": "INFO|WARNING|ERROR",
  "message": "Operation description",
  "trace_id": "unique-trace-id-uuid"
}
```

---

## 🔍 Testing Scenarios

### Scenario 1: Single Cycle Test
```bash
curl http://localhost:8000/api/run-single-cycle
```

### Scenario 2: Continuous Monitoring (5 seconds/cycle)
```bash
# Start
curl http://localhost:8000/api/run-continuous

# Monitor logs
curl http://localhost:8000/api/logs?count=20

# Stop when done
curl http://localhost:8000/api/stop-simulation
```

### Scenario 3: Real-Time Dashboard (WebSocket)
```javascript
// Browser console
const ws = new WebSocket('ws://localhost:8000/ws/logs');
ws.onmessage = (event) => {
  const log = JSON.parse(event.data);
  console.log(`[${log.log.level}] ${log.log.message}`);
};
```

---

## 📊 Expected Log Output Sample

```
2024-04-04T10:25:30.123Z - INFO - ============================================================
2024-04-04T10:25:30.124Z - INFO - 📊 SIMULATION CYCLE 1 STARTED
2024-04-04T10:25:30.125Z - INFO - ============================================================
2024-04-04T10:25:30.234Z - INFO - ✓ User data fetched successfully - User: Alice Johnson (ID: 1001)
2024-04-04T10:25:30.567Z - INFO - ✓ Email validated for Alice Johnson: alice@example.com
2024-04-04T10:25:30.789Z - INFO - ✓ Transaction processed successfully - TXN: TXN002, Amount: $89.99, Category: entertainment
2024-04-04T10:25:31.012Z - INFO - ✓ Metrics calculated for user 1001: Score=67, Activities=23, Status=active
2024-04-04T10:25:31.234Z - INFO - ✓ Report generated - Report ID: RPT_1712419530, Users: 5, Transactions: 5
2024-04-04T10:25:31.456Z - INFO - ✓ Cleanup completed - Removed 8 old records, Freed 20.0MB space
2024-04-04T10:25:31.567Z - INFO - ✅ CYCLE 1 COMPLETED
```

---

## 🎯 Use Cases

1. **Development**: Test single cycles during development
2. **Testing**: Run continuous simulation to generate test logs
3. **Monitoring**: Use WebSocket for real-time dashboard
4. **Grafana Integration**: Send logs to Grafana Loki for visualization
5. **Error Tracking**: Observe error rates and patterns with 2 different error types

---

## 📌 Next Steps

1. Start the server: `uvicorn backend.main:app --reload`
2. Run `/api/run-continuous` to start logging
3. View logs via `/api/logs` or WebSocket `/ws/logs`
4. Monitor in Grafana Loki (if configured)
5. Use `/api/stop-simulation` to stop when done

---

Happy logging! 🚀
