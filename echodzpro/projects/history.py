"""Per-profile reversible commands. No Qt dependency."""
from dataclasses import dataclass, replace
from echodzpro.picking import PickingCatalog
from echodzpro.domain.identity import index, text
import sys
from weakref import WeakSet


def snapshot_cost(catalog):
    """Conservative logical estimate, counting shared pick objects again.
    Excludes the immutable original Profile, which is not copied by commands.
    Not a bound on process RSS or transient allocations.
    """
    return 512 + sum(512 + sys.getsizeof(h.name) + sys.getsizeof(h.color)
                     + sum(512 + sys.getsizeof(k.source.stream)
                           for k in h.picks) for h in catalog.horizons)


@dataclass(frozen=True, slots=True)
class Change:
    label: str
    before: PickingCatalog
    after: PickingCatalog
    cost: int
    serial: int = 0

class HistoryPool:
    """Project-wide logical budget for picking snapshots, without preallocation."""
    def __init__(self,limit=256*1024**2):
        self.limit=index(limit,'Project picking history budget')
        self.histories=WeakSet()
        self.serial=0
    def register(self,history):
        self.histories.add(history)
    def unregister(self,history):
        self.histories.discard(history)
    def plan(self,target,proposed):
        states={h:(list(proposed),[]) if h is target else (list(h._undo),list(h._redo))
                for h in self.histories}
        total=sum(c.cost for undo,redo in states.values() for c in undo+redo)
        while total>self.limit:
            candidates=[(stack[0].serial,h,stack) for h,(undo,redo) in states.items()
                        for stack in (undo,redo) if stack and not (h is target and stack is undo and len(stack)==1)]
            if not candidates:raise ValueError('Project picking history exceeds its memory budget.')
            _,_,stack=min(candidates,key=lambda item:item[0])
            total-=stack.pop(0).cost
        return states


class History:
    def __init__(self, catalog, *, max_commands=100, max_bytes=64*1024**2, pool=None):
        if not isinstance(catalog, PickingCatalog):
            raise TypeError("Expected PickingCatalog.")
        self._current = catalog
        self._max_commands = index(max_commands, "History command limit")
        self._max_bytes = index(max_bytes, "History byte limit")
        self._undo = []
        self._redo = []
        self._busy = False
        self._pool=pool
        if pool is not None:pool.register(self)

    @property
    def current(self): return self._current
    @property
    def can_undo(self): return bool(self._undo)
    @property
    def can_redo(self): return bool(self._redo)
    @property
    def retained_bytes(self): return sum(x.cost for x in self._undo + self._redo)
    @property
    def undo_label(self): return self._undo[-1].label if self._undo else None
    @property
    def redo_label(self): return self._redo[-1].label if self._redo else None

    def _idle(self):
        if self._busy:
            raise RuntimeError("Reentrant history operation.")

    def _rebind_navigation(self, catalog, *, check):
        """Keep the command history when the original trace grid gains navigation."""
        self._idle()
        rebound = {self._current: catalog}

        def rebind(snapshot):
            if snapshot not in rebound:
                rebound[snapshot] = snapshot._with_navigation(catalog.profile)
            return rebound[snapshot]

        undo = [replace(c, before=rebind(c.before), after=rebind(c.after)) for c in self._undo]
        redo = [replace(c, before=rebind(c.before), after=rebind(c.after)) for c in self._redo]
        check()
        self._undo, self._redo, self._current = undo, redo, catalog

    def apply(self, label, operation):
        self._idle()
        text(label, "Command label")
        self._busy = True
        try:
            before = self._current
            # Reserve identifiers from abandoned redo branches without changing
            # exact snapshots returned by undo/redo.
            high = max([before.next_id] + [c.after.next_id for c in self._redo])
            base = before if high == before.next_id else before._copy(next_id=high)
            after = operation(base)
            if after is base:
                return before
            if not isinstance(after, PickingCatalog) or after.profile is not before.profile:
                raise ValueError("Command must return a catalog for the same original profile.")
            if after is before:
                return before
            cost = snapshot_cost(before) + snapshot_cost(after) + sys.getsizeof(label)
            if self._pool is not None:self._pool.serial+=1
            entry = Change(label, before, after, cost,0 if self._pool is None else self._pool.serial)
            # Calculate all changes before publishing. Oversized commands are
            # rejected, not silently committed without an undo entry.
            if not self._max_commands or cost > self._max_bytes:
                raise ValueError("Command exceeds history budget.")
            undo = self._undo + [entry]
            total = sum(x.cost for x in undo)
            first = 0
            while len(undo)-first > self._max_commands or total > self._max_bytes:
                total -= undo[first].cost
                first += 1
            undo=undo[first:]
            if self._pool is not None:
                states=self._pool.plan(self,undo)
                for history,(undos,redos) in states.items():
                    history._undo,history._redo=undos,redos
            else:self._undo,self._redo=undo,[]
            self._current=after
            return after
        finally:
            self._busy = False

    def undo(self):
        self._idle()
        if self._undo:
            x = self._undo[-1]
            self._undo, self._redo, self._current = self._undo[:-1], self._redo+[x], x.before
        return self._current

    def redo(self):
        self._idle()
        if self._redo:
            x = self._redo[-1]
            self._undo, self._redo, self._current = self._undo+[x], self._redo[:-1], x.after
        return self._current
