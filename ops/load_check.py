"""Small local, authenticated read workload against the isolated HTTPS rehearsal."""

import asyncio
import math
import secrets
import ssl
import statistics
import time
import uuid

import httpx

from stage_init import root


async def run():
    trust = ssl.create_default_context(cafile=str(root / "tls" / "server.crt"))
    start = time.perf_counter()
    timings = []
    failures = []

    async def customer(index):
        async with httpx.AsyncClient(
            base_url="https://127.0.0.1:58443/api/v1/",
            trust_env=False,
            verify=trust,
            timeout=12,
        ) as client:
            res = await client.post(
                "auth/register",
                json={
                    "email": uuid.uuid4().hex + "@example.com",
                    "password": secrets.token_hex(20) + "!8",
                    "full_name": "Rehearsal Customer",
                },
            )
            client.headers["Authorization"] = "Bearer " + res.raise_for_status().json()["access_token"]
            account = (await client.get("accounts")).raise_for_status().json()[0]
            aid = account["account_id"]
            links = [
                "notifications",
                "notifications/unread-count",
                "accounts",
                "accounts/" + aid + "/statement?preset=thirty",
                "beneficiaries",
                "accounts/" + aid + "/transfers",
            ]
            for iteration in range(30):
                url = links[(iteration + index) % len(links)]
                try:
                    r = await client.get(url)
                    data = r.raise_for_status().json()
                    if url == "accounts":
                        assert data[0]["account_id"] == aid
                    if "/statement" in url:
                        assert data["account_number"] == account["account_number"]
                        assert data["opening"] == data["closing"] == "0.00"
                    if url == "notifications":
                        assert [row["event_type"] for row in data["items"]] == ["SIGNED_IN"]
                    timings.append(r.elapsed.total_seconds() * 1000)
                except (httpx.HTTPError, AssertionError, ValueError) as exc:
                    failures.append(type(exc).__name__)
            (await client.post("auth/logout")).raise_for_status()

    await asyncio.gather(*(customer(i) for i in range(8)))
    seconds = time.perf_counter() - start
    timings.sort()
    print(
        "customers=8 successful_reads=",
        len(timings),
        "errors=",
        len(failures),
        "elapsed_s=",
        round(seconds, 2),
    )
    if not timings:
        raise RuntimeError("No successful reads")
    print(
        "Median, p95, p99, maximum (ms)",
        [
            round(v, 2)
            for v in [
                statistics.median(timings),
                timings[math.ceil(0.95 * len(timings)) - 1],
                timings[math.ceil(0.99 * len(timings)) - 1],
                max(timings),
            ]
        ],
    )
    if failures or len(timings) != 240:
        raise RuntimeError("Failed reads")


if __name__ == "__main__":
    asyncio.run(run())
