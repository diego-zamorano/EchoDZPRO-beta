"""Chronological, bounded session journal. No acoustic data copies."""
from dataclasses import dataclass
from typing import Callable

@dataclass(frozen=True)
class Action:
    label: str
    undo: Callable[[], None] | None = None
    redo: Callable[[], None] | None = None
    picking: bool = False

class SessionHistory:
    def __init__(self, limit=20):
        if type(limit) is not int or limit < 1: raise ValueError("Invalid history limit")
        self.limit=limit
        self.actions=[]
        self.cursor=0
    def clear(self):
        self.actions.clear(); self.cursor=0
    def record(self,label,undo=None,redo=None,*,picking=False):
        if (undo is None)!=(redo is None): raise ValueError("Both callbacks required")
        self.actions=(self.actions[:self.cursor]+[Action(label,undo,redo,picking)])[-self.limit:]
        self.cursor=len(self.actions)
    @property
    def can_undo(self):
        return self.cursor>0 and self.actions[self.cursor-1].undo is not None
    @property
    def can_redo(self):
        return self.cursor<len(self.actions) and self.actions[self.cursor].redo is not None
    def undo(self):
        if not self.can_undo: return False
        self.actions[self.cursor-1].undo()
        self.cursor-=1
        return True
    def redo(self):
        if not self.can_redo: return False
        self.actions[self.cursor].redo()
        self.cursor+=1
        return True
    def move_to(self,target):
        if type(target) is not int or not 0<=target<=len(self.actions): raise ValueError("Invalid history position")
        while self.cursor>target:
            if not self.undo(): break
        while self.cursor<target:
            if not self.redo(): break
        return self.cursor

def record_change(journal,label,history,before,after,*,picking):
    """Delegate to original bounded histories; never undo a different command
    if its snapshot was evicted. References are not copies of amplitudes."""
    if before is after: return
    if picking:
        # Keep only tiny identity tokens in the journal. History owns the
        # snapshots; otherwise evicted large pickings stay alive via closures.
        before_token=before._snapshot_identity;after_token=after._snapshot_identity
        source=before.profile.source
        def transition_picking(reverse):
            old,new=(after_token,before_token) if reverse else (before_token,after_token)
            entries=history._undo if reverse else history._redo
            current=history.current
            if current._snapshot_identity is not old or current.profile.source != source or not entries:
                raise RuntimeError('This history state is no longer available.')
            expected=entries[-1].before if reverse else entries[-1].after
            if expected._snapshot_identity is not new or expected.profile.source != source:
                raise RuntimeError('This history state was evicted or changed.')
            result=history.undo() if reverse else history.redo()
            if result._snapshot_identity is not new:raise RuntimeError('Unexpected history state.')
        journal.record(label,lambda:transition_picking(True),lambda:transition_picking(False),picking=True)
        return
    def same_state(actual, saved):
        return actual is saved or (picking and actual._snapshot_identity is saved._snapshot_identity
                                    and actual.profile.source == saved.profile.source)

    def transition(reverse):
        old,new=(after,before) if reverse else (before,after)
        entries=history._undo if reverse else history._redo
        if not same_state(history.current, old) or not entries:
            raise RuntimeError("This history state is no longer available.")
        expected=(entries[-1].before if reverse else entries[-1].after) if picking else entries[-1]
        if not same_state(expected, new):
            raise RuntimeError("This history state was evicted or changed.")
        result=history.undo() if reverse else history.redo()
        if not same_state(result, new): raise RuntimeError("Unexpected history state.")
    journal.record(label,lambda:transition(True),lambda:transition(False),picking=picking)


def record_processing_group(journal, label, changes):
    """Undo or redo all members only when every recipe snapshot is available."""
    if not changes:
        return

    def transition(reverse):
        for history, before, after in changes:
            old, new = (after, before) if reverse else (before, after)
            entries = history._undo if reverse else history._redo
            if history._busy or history.current is not old or not entries or entries[-1] is not new:
                raise RuntimeError("A group processing history state was changed or evicted.")
        for history, _, _ in changes:
            (history.undo if reverse else history.redo)()

    journal.record(label, lambda: transition(True), lambda: transition(False))
