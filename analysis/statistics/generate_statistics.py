"""Exact distribution helpers used by the current full snapshot analysis."""
import math

def _power_edges(maximum: int) -> list[int]:
    edges = [0, 1]
    while edges[-1] <= maximum:
        edges.append(edges[-1] * 2)
    return edges



def _distribution(connection, query: str, column: str) -> dict:
    row = connection.execute(f'''SELECT count({column}), min({column}), avg({column}),
        quantile_cont({column}, 0.5), quantile_cont({column}, 0.95), max({column})
        FROM ({query})''').fetchone()
    return dict(zip(("n", "min", "mean", "median", "p95", "max"), row))



def _histogram(connection, query: str, edges: list[float]) -> list[dict]:
    """Count [lower, upper) classes exactly; final upper is strictly above max."""
    connection.execute("CREATE OR REPLACE TEMP TABLE bins (lower DOUBLE, upper DOUBLE)")
    connection.executemany("INSERT INTO bins VALUES (?, ?)", list(zip(edges, edges[1:])))
    rows = connection.execute(f'''SELECT b.lower, b.upper, count(x.value)
        FROM bins b LEFT JOIN ({query}) x ON x.value >= b.lower AND x.value < b.upper
        GROUP BY b.lower, b.upper ORDER BY b.lower''').fetchall()
    result = [dict(lower=lo, upper=hi, count=n) for lo, hi, n in rows]
    expected = connection.execute(f"SELECT count(value) FROM ({query})").fetchone()[0]
    if sum(row["count"] for row in result) != expected:
        raise AssertionError("Histogram classes lost data")
    return result

