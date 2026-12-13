"""Bounded idempotent bulk transport shared by the current lexical indexes."""
import json
import time
META_FIELDS = ("column_id", "table_id", "column_index", "header", "source")

def send_bulk(client, index: str, items: list, errors, retries: int = 2) -> dict:
    """Retry only failed transient items, using stable index IDs; log every error."""
    pending = items
    attempts = retry_count = 0
    while pending:
        attempts += 1
        try:
            response = client.bulk(index=index, operations=b"".join(payload for _, payload in pending), refresh=False)
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            transient = status in (429, 502, 503, 504) or isinstance(exc, (ConnectionError, TimeoutError))
            # elastic_transport transport failures have no HTTP status; retries
            # are explicit and use idempotent IDs, never client-hidden retries.
            from elastic_transport import ConnectionError as ESConnectionError, ConnectionTimeout
            transient = transient or isinstance(exc, (ESConnectionError, ConnectionTimeout))
            errors.write(json.dumps({"attempt":attempts, "ids":[oid for oid,_ in pending],
                                     "transport_error":type(exc).__name__, "status":status}) + "\n")
            if not transient or attempts > retries:
                raise
            retry_count += 1
            time.sleep(min(2 ** (attempts - 1), 4))
            continue
        results = response.get("items", [])
        if len(results) != len(pending):
            raise RuntimeError("Bulk response has unexpected item count")
        failed, fatal = [], False
        for item, result in zip(pending, results):
            result = result["index"]
            if result.get("_id") != item[0]:
                raise RuntimeError("Bulk response ID mismatch")
            status = result["status"]
            if not (200 <= status < 300):
                errors.write(json.dumps({"id":item[0], "attempt":attempts, "status":status,
                                         "error":result.get("error")}) + "\n")
                failed.append(item)
                fatal |= status not in (429, 502, 503, 504)
        if not failed:
            break
        if fatal or attempts > retries:
            raise RuntimeError("Unresolved bulk item errors; scope cannot be promoted")
        pending = failed
        retry_count += 1
        time.sleep(min(2 ** (attempts - 1), 4))
    return {"bulk_calls":attempts, "retries":retry_count}

