"""Recheck overlapping India result pages against the published position count."""
import time

from gcc_public_boards import Board, RateLimitError


class IndiaPositions(Board):
    shortfall = None

    def fetch_jobs(self, *args, **kwargs):
        page = super().fetch_jobs(*args, **kwargs)
        if not page and self.shortfall:
            raise RateLimitError(self.shortfall)
        return page

    def positions(self, get, base, domain, timeout):
        seen, overlaps = {}, []
        start, expected = 0, None
        self.shortfall = None
        for _ in range(106):
            recovering = expected is not None and start >= expected
            if recovering:
                if not overlaps:
                    break
                offset = overlaps.pop(0)
                time.sleep(1)
            else:
                offset = start
            try:
                data = get(base + "/api/pcsx/search", timeout, params={
                    "domain": domain, "location": "India", "start": offset, "num": 10,
                }).json()["data"]
            except RateLimitError as exc:
                if not seen:
                    raise
                self.shortfall = str(exc)
                break
            rows, total = data["positions"], data["count"]
            if type(total) is not int or total < 0 or not isinstance(rows, list):
                raise RateLimitError("Invalid Eightfold inventory")
            if expected is None:
                expected = total
            if total != expected:
                self.shortfall = "Eightfold inventory changed during pagination"
                break
            before = len(seen)
            for row in rows:
                key = str(row["id"])
                if not key.isdecimal() or row["positionUrl"] != f"/careers/job/{key}":
                    raise RateLimitError("Invalid Eightfold position")
                seen[key] = row
            if len(seen) >= expected or not rows:
                break
            if not recovering:
                if len(seen) - before < len(rows) and len(overlaps) < 6:
                    # Reordering can move a missing row to either side of
                    # the boundary. Check both halves within the same budget.
                    for shifted in (max(1, start - 5), start + 5):
                        if shifted < expected and shifted not in overlaps and len(overlaps) < 6:
                            overlaps.append(shifted)
                start += len(rows)
        if not self.shortfall and len(seen) != expected:
            self.shortfall = f"Eightfold returned {len(seen)} unique positions of {expected}"
        return list(seen.values())
