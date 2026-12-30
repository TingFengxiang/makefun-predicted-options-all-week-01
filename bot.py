"""Quiet Tide. Options only, on the predicted.gg paper account."""

import argparse
from dataclasses import dataclass
from datetime import datetime, time as wall_time, timedelta, timezone
from decimal import Decimal
import http.client
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.parse import urlsplit


HOST = "api.predicted.gg"
BATCHES = (
    "2026-12-30T04:00:00Z",
    "2026-12-31T14:00:00Z",
    "2027-01-02T14:00:00Z",
    "2027-01-03T14:00:00Z",
)
LEGS = (
    ("BTC_USDC-29JAN27-30000-C", "0.01"),
    ("ETH_USDC-29JAN27-850-C", "0.1"),
)
US_CALLS = (
    "INTC270115C00050000",
    "INTC270115C00045000",
    "INTC270115C00055000",
    "INTC270115C00040000",
)
BRAKE = Decimal("99500")
GAMMA = 10


def utc(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def stamp(when):
    return when.isoformat(timespec="seconds").replace("+00:00", "Z")


DERIBIT_END = utc("2027-01-04T12:00:00Z")
FLATTEN = utc("2027-01-04T19:30:00Z")
US_END = utc("2027-01-04T20:00:00Z")
SELL_END = utc("2027-01-04T21:15:00Z")
EXIT = utc("2027-01-04T21:50:00Z")


def in_session(now):
    return (now.weekday() < 5 and now.date().isoformat() != "2027-01-01"
            and wall_time(14, 30) <= now.time() < wall_time(21))


def new_state():
    return dict(seq=int(time.time()), completed=[], braked=False, us_bought=False,
                us_symbol=None, sold_flat=False, cooldowns={}, attempts=[])


def save(path, state):
    """Keep the old snapshot intact until the new one is fully written."""
    out = tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False)
    tmp = Path(out.name)
    try:
        with out:
            json.dump(state, out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class PaperAPI:
    def __init__(self, key):
        url = urlsplit(os.getenv("PREDICTED_API_URL", "https://" + HOST))
        if (url.scheme != "https" or url.hostname != HOST or url.username is not None
                or url.path not in ("", "/") or url.query or url.fragment or url.port == 0):
            raise ValueError("Only the predicted.gg paper API is allowed")
        self.port = url.port or 443
        self.headers = {"User-Agent": "quiet-tide-paper-bot/1.0 (python)",
                        "Accept": "application/json", "Authorization": "Bearer " + key}

    def request(self, method, path, order=None):
        connection = http.client.HTTPSConnection(HOST, self.port, timeout=20)
        try:
            headers = self.headers.copy()
            body = None
            if order is not None:
                body = json.dumps(order)
                headers["Content-Type"] = "application/json"
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            if order is not None:
                return response.status
            if not 200 <= response.status < 300:
                raise RuntimeError(f"GET {path} HTTP {response.status}")
            return json.loads(response.read())
        finally:
            connection.close()

    def get(self, path):
        for retry in range(5):
            try:
                return self.request("GET", path)
            except (OSError, http.client.HTTPException):
                if retry == 4:
                    raise
                time.sleep(2 ** retry)


@dataclass(frozen=True)
class Order:
    group: str
    symbol: str
    qty: str
    side: str = "buy"

    def in_window(self, now):
        if self.side == "sell":
            deribit = self.symbol.endswith(("-C", "-P"))
            return now <= SELL_END and (deribit or in_session(now))
        if self.group == "us":
            return now <= US_END and in_session(now)
        return utc(self.group) <= now < DERIBIT_END

    def payload(self, tag):
        return dict(symbol=self.symbol, qty=self.qty, side=self.side, type="market",
                    time_in_force="gtc", asset_class="option", client_order_id=tag)


def remaining_legs(state, batch):
    """Even an interrupted request may have reached the paper exchange."""
    tried = {a["symbol"] for a in state["attempts"] if a["group"] == batch}
    return [Order(batch, s, q) for s, q in LEGS if s not in tried]


def plan(now, equity, positions, state):
    """Update the cycle flags and return the orders due on this snapshot."""
    if equity < BRAKE and positions:
        state["braked"] = True
    for item in positions:
        if item["symbol"] in US_CALLS:
            state.update(us_bought=True, us_symbol=item["symbol"])
    closing = state["braked"] or now >= FLATTEN
    if closing:
        state["sold_flat"] = not positions
    if now > SELL_END:
        return []

    orders = []
    if closing:
        for item in positions:
            if item.get("asset_class", "option") != "option":
                continue
            sale = Order("exit", item["symbol"], item["qty"], "sell")
            if sale.in_window(now):
                orders.append(sale)
    if state["braked"]:
        return orders

    if now < DERIBIT_END:
        for batch in BATCHES:
            if now < utc(batch) or batch in state["completed"]:
                continue
            remaining = remaining_legs(state, batch)
            if remaining:
                orders.extend(remaining)
            else:
                state["completed"].append(batch)

    uncertain = any(a["group"] == "us" and a["result"] == "unknown"
                    for a in state["attempts"])
    if not state["us_bought"] and not uncertain:
        for symbol in US_CALLS:
            call = Order("us", symbol, "1")
            if call.in_window(now) and state["cooldowns"].get(symbol) != now.date().isoformat():
                orders.append(call)
                break
    return orders


def reserve(state, commit, order):
    tag = f"mf1.{commit}.{state['seq']}"
    state["seq"] += 1
    attempt = dict(group=order.group, symbol=order.symbol, tag=tag, result="unknown")
    state["attempts"].append(attempt)
    return attempt


def record_result(state, attempt, status, now):
    group, symbol = attempt["group"], attempt["symbol"]
    if status is not None:
        attempt["http"] = status
        if 200 <= status < 300:
            attempt["result"] = "accepted"
            if group == "us":
                state.update(us_bought=True, us_symbol=symbol, sold_flat=False)
        elif 400 <= status < 500 and status != 408:
            attempt["result"] = "refused"
            if group == "us":
                state["cooldowns"][symbol] = now.date().isoformat()
    if group in BATCHES and not remaining_legs(state, group):
        state["completed"].append(group)


def submit(api, path, state, commit, order, actions):
    attempt = reserve(state, commit, order)
    save(path, state)
    # An earlier request or the disk write may have crossed a cutoff.
    now = datetime.now(timezone.utc)
    if not order.in_window(now):
        state["attempts"].pop()
        save(path, state)
        actions.append(f"window closed for {order.symbol}")
        return
    tag = attempt["tag"]
    try:
        status = api.request("POST", "/v1/orders", order.payload(tag))
    except (OSError, http.client.HTTPException):
        status = None
    record_result(state, attempt, status, now)
    actions.append(f"{tag} {order.side} {order.qty} {order.symbol} "
                   f"{attempt['result']} HTTP={status}")
    save(path, state)


def held_positions(response):
    items = response["items"] if isinstance(response, dict) else response
    held = []
    for item in items:
        # Keep the API's exact decimal representation for liquidation.
        qty = item["qty"]
        if not isinstance(qty, str) or not Decimal(qty).is_finite():
            raise ValueError("Invalid position quantity")
        if Decimal(qty) != 0:
            held.append(item)
    return held


def cycle(api, path, commit, dry):
    actions = []
    equity = count = "?"
    try:
        state = json.loads(path.read_text()) if path.exists() else new_state()
        equity = Decimal(api.get("/v1/account")["equity"])
        if not equity.is_finite():
            raise ValueError("Invalid equity")
        positions = held_positions(api.get("/v1/positions"))
        count = len(positions)
        now = datetime.now(timezone.utc)
        orders = plan(now, equity, positions, state)
        if state["braked"]:
            actions.append("braked")
        if state["sold_flat"]:
            actions.append("flat")
        if not dry:
            save(path, state)
        for order in orders:
            if dry:
                actions.append(f"would {order.side} {order.qty} {order.symbol}")
            else:
                submit(api, path, state, commit, order, actions)
        return True
    except Exception as error:
        # Never include arbitrary exception text, headers or response bodies.
        actions.append(f"cycle error {type(error).__name__}")
        return False
    finally:
        print(f"{stamp(datetime.now(timezone.utc))} equity={equity} positions={count} "
              f"actions={' | '.join(actions) or 'hold'}", flush=True)


def check_recovery():
    """Simulate serialized checkpoints, refusals and a latched brake in memory."""
    state = new_state()
    commit = "0123abcd"
    seq = state["seq"]
    first = utc(BATCHES[0])
    btc, eth = plan(first, BRAKE, [], state)
    attempt = reserve(state, commit, btc)
    assert attempt["tag"] == f"mf1.{commit}.{seq}"
    state = json.loads(json.dumps(state))
    assert plan(first, BRAKE, [], state) == [eth] and not state["completed"]
    attempt = reserve(state, commit, eth)
    assert attempt["tag"] == f"mf1.{commit}.{seq + 1}"
    record_result(state, attempt, 422, first)
    assert state["completed"] == [BATCHES[0]] and not plan(first, BRAKE, [], state)
    assert len(plan(utc(BATCHES[-1]), BRAKE, [], state)) == 6
    assert not plan(DERIBIT_END, BRAKE, [], state)

    session = utc("2026-12-30T15:00:00Z")
    for symbol in US_CALLS:
        call, = plan(session, BRAKE, [], state)
        assert call == Order("us", symbol, "1")
        record_result(state, reserve(state, commit, call), 422, session)
        session += timedelta(minutes=10)
    assert not plan(session, BRAKE, [], state)
    session += timedelta(days=1)
    orders = plan(session, BRAKE, [], state)
    assert orders[-1] == Order("us", US_CALLS[0], "1")
    attempt = reserve(state, commit, orders[-1])
    interrupted = json.loads(json.dumps(state))
    assert all(o.group != "us" for o in plan(session, BRAKE, [], interrupted))
    record_result(state, attempt, 201, session)
    assert state["us_bought"] and state["us_symbol"] == US_CALLS[0]
    assert all(o.group != "us" for o in plan(session, BRAKE, [], state))

    holdings = held_positions({"items": [{"symbol": btc.symbol, "qty": "0.0100"},
                                         {"symbol": eth.symbol, "qty": "0"},
                                         {"symbol": US_CALLS[0], "qty": "1"}]})
    weekend = utc(BATCHES[-1])
    assert plan(weekend, BRAKE - 1, holdings, state) == [
        Order("exit", btc.symbol, "0.0100", "sell")]
    state = json.loads(json.dumps(state))
    assert state["braked"] and not plan(weekend, BRAKE + 1, [], state)
    assert state["sold_flat"]
    assert len(plan(FLATTEN, BRAKE + 1, holdings, state)) == 2


def self_test():
    check_recovery()
    times = [utc(t) for t in BATCHES]
    assert times == sorted(set(times)) and len(times) == 4
    assert times[-1] < DERIBIT_END < FLATTEN < US_END < SELL_END < EXIT
    assert GAMMA == 10 and BRAKE == 99500
    assert [q for _, q in LEGS] == ["0.01", "0.1"]
    assert len(set(US_CALLS)) == 4
    assert not in_session(utc("2027-01-01T16:00:00Z"))
    assert not in_session(times[-1]) and in_session(FLATTEN)
    second = timedelta(seconds=1)
    opening = utc("2027-01-04T14:30:00Z")
    close = utc("2027-01-04T21:00:00Z")
    assert not in_session(opening - second) and in_session(opening)
    assert in_session(close - second) and not in_session(close)
    crypto = Order(BATCHES[0], *LEGS[0])
    call = Order("us", US_CALLS[0], "1")
    assert crypto.in_window(DERIBIT_END - second) and not crypto.in_window(DERIBIT_END)
    assert call.in_window(US_END) and not call.in_window(US_END + second)
    holdings = [{"symbol": crypto.symbol, "qty": "0.0400"},
                {"symbol": call.symbol, "qty": "1"}]
    state = new_state()
    assert not plan(FLATTEN - second, BRAKE, holdings, state)
    assert [o.qty for o in plan(FLATTEN, BRAKE, holdings, state)] == ["0.0400", "1"]
    assert [o.symbol for o in plan(close, BRAKE, holdings, state)] == [crypto.symbol]
    assert len(plan(SELL_END, BRAKE, holdings, state)) == 1
    assert not plan(SELL_END + second, BRAKE, holdings, state)
    buys = len(times) * len(LEGS) + 1
    sells = len(LEGS) + 1
    orders = plan(times[-1], BRAKE, [], new_state())
    assert len(orders) == 8
    orders.append(call)
    holdings = [{"symbol": s, "qty": str(len(times) * Decimal(q))} for s, q in LEGS]
    holdings.append({"symbol": call.symbol, "qty": "1"})
    orders.extend(plan(FLATTEN, BRAKE, holdings, new_state()))
    assert len(orders) == buys + sells == 12 and len(orders) >= 10
    assert sum(o.side == "sell" for o in orders) == sells
    state = new_state()
    tags = set()
    for order in orders:
        tag = reserve(state, "0123abcd", order)["tag"]
        payload = order.payload(tag)
        assert payload["asset_class"] == "option" and payload["qty"] == order.qty
        assert payload["type"] == "market" and payload["time_in_force"] == "gtc"
        assert re.fullmatch(r"mf1\.[0-9a-fA-F]{8}\.[0-9]+", payload["client_order_id"])
        tags.add(payload["client_order_id"])
    assert len(tags) == len(orders) and len(tags) / len(orders) >= 0.80
    print(f"Paper options, gamma={GAMMA}. All times UTC.")
    for batch in BATCHES:
        print(batch, "buy", ", ".join(f"{q} {s}" for s, q in LEGS))
    print("US: one contract 14:30–21:00 on weekdays except Jan 1:", ", ".join(US_CALLS))
    print("Deribit cutoff", stamp(DERIBIT_END), "US cutoff", stamp(US_END))
    print("Flatten", stamp(FLATTEN), "through", stamp(SELL_END), "exit", stamp(EXIT))
    print(f"Brake below {BRAKE} with holdings. Plan: {buys} buys + {sells} sells = "
          f"{len(orders)} option fills, 100% tagged, 0 out of class, bind excluded. "
          "Self-test passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--self-test", action="store_true")
    modes.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0

    key = os.getenv("CT_API_KEY")
    commit = os.getenv("RACE_COMMIT8", "")
    if not key:
        parser.error("CT_API_KEY is required")
    if not args.dry_run and not re.fullmatch(r"[0-9a-fA-F]{8}", commit):
        parser.error("RACE_COMMIT8 must be eight hex digits")
    try:
        api = PaperAPI(key)
        poll = max(60, int(os.getenv("POLL_SEC", "600")))
    except ValueError:
        parser.error("Invalid paper API URL or poll interval")
    path = Path(os.getenv("STATE_FILE", "bot-state.json"))
    if args.dry_run:
        return 0 if cycle(api, path, commit, True) else 1
    while datetime.now(timezone.utc) < EXIT:
        cycle(api, path, commit, False)
        remaining = (EXIT - datetime.now(timezone.utc)).total_seconds()
        time.sleep(max(0, min(poll, remaining)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
