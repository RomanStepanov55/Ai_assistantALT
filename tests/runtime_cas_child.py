"""Real subprocess used by the multi-process compare-and-swap test.

Usage: python runtime_cas_child.py <db> <cycle> <ready> <go> <tag>

It reads the durable generation, waits for the parent's go signal, then tries a
compare-and-swap write against the generation it observed. Exit codes:
0 success, 3 CheckpointConflict, 5 timeout, 4 anything else.
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from brain.local_event_store import CheckpointConflict, LocalEventStore


def main():
    db, cycle, ready, go, tag = sys.argv[1:6]
    store = LocalEventStore(db)
    generation = store.checkpoint_generation(cycle)
    with open(ready, "w", encoding="utf-8") as handle:
        handle.write(str(generation))
    deadline = time.time() + 30
    while not os.path.exists(go):
        if time.time() > deadline:
            os._exit(5)
        time.sleep(0.02)
    try:
        result = store.save_runtime_checkpoint(
            cycle,
            checkpoint={"cycle_id": cycle, "status": "PLANNING", "goal": tag},
            revision=int(tag),
            expected_generation=generation,
        )
    except CheckpointConflict:
        os._exit(3)
    except Exception as exc:  # pragma: no cover - surfaced via exit code
        print(type(exc).__name__, exc)
        os._exit(4)
    print(result["generation"])
    os._exit(0)


if __name__ == "__main__":
    main()
