"""Confirm and transactionally publish generated SEG-Y outputs."""
import os
from pathlib import Path
from PySide6.QtWidgets import QMessageBox


def _check_foreign_provenance(destinations):
    destinations={Path(p).absolute() for p in destinations}
    for dest in destinations:
        if dest.suffix.lower() not in ('.sgy','.segy'):continue
        for suffix in ('.merge.json','.equidistance.json','.verticalcrop.json'):
            side=Path(str(dest)+suffix)
            if side not in destinations and (side.exists() or side.is_symlink()):
                raise ValueError(f'{dest.name} has existing {suffix} provenance from another operation; choose a different filename.')


def confirm_outputs(parent, destinations, sources):
    destinations=[Path(p).absolute() for p in destinations]
    sources=[Path(p).absolute() for p in sources]
    _check_foreign_provenance(destinations)
    state={}
    for dest in destinations:
        if dest.is_symlink(): raise ValueError(f'Cannot replace a symbolic link: {dest.name}')
        if any(dest == source or (dest.exists() and source.exists() and os.path.samefile(dest,source)) for source in sources):
            raise ValueError(f'The output would replace an original source: {dest.name}')
        if dest.exists():
            if not dest.is_file(): raise ValueError(f'Not a regular file: {dest.name}')
            s=dest.stat();state[dest]=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        else: state[dest]=None
    existing=[p.name for p,v in state.items() if v is not None]
    if existing:
        answer=QMessageBox.question(parent,'Replace existing files?',
            'Replace the following existing output files?\n\n'+'\n'.join(existing),
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes:return None
    return state


def publish_outputs(pairs, state, backup_directory, token):
    """Verify confirmed targets, keep rollback links, publish without touching inputs."""
    pairs=[(Path(a),Path(b).absolute()) for a,b in pairs]
    _check_foreign_provenance(state)
    staged_destinations={b for _,b in pairs}
    # An old picking beside a new segment must never be silently left stale.
    if any(p.suffix.lower()=='.epick' and value is not None and p not in staged_destinations
           for p,value in state.items()):
        raise ValueError('An existing picking has no replacement. Move or rename it before exporting.')
    for dest,expected in state.items():
        if dest.is_symlink():raise ValueError('An output changed after confirmation.')
        if dest.exists():
            s=dest.stat();actual=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        else:actual=None
        if actual!=expected:raise ValueError('An output changed after confirmation; export cancelled.')
    backups={};published=[]
    try:
        for i,(_,dest) in enumerate(pairs):
            if state[dest] is not None:
                backup=Path(backup_directory)/f'backup-{i}'
                os.link(dest,backup);backups[dest]=backup
        token.check()
        for staged,dest in pairs:
            if state[dest] is None:os.link(staged,dest)
            else:os.replace(staged,dest)
            published.append(dest)
    except BaseException:
        for dest in reversed(published):
            if dest in backups:os.replace(backups[dest],dest)
            else:dest.unlink(missing_ok=True)
        raise
