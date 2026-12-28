"""Present only profile facts recorded in the current 3D snapshot."""


def profile_information(name, metadata, track, *, local_crs=None):
    """Return readable information without inventing acquisition metadata.

    Navigation and mesh sizes are display counts, not acquisition sizes.
    References describe the native layer rather than an inferred common datum.
    """
    metadata=metadata if isinstance(metadata,dict) else {}
    track=track if isinstance(track,dict) else {}
    def value(text):
        return text.strip() if isinstance(text,str) and text.strip() else 'Unknown'
    modality=metadata.get('modality') or track.get('modality')
    lines=[f"Profile: {value(name)}",f"Mode: {value(modality)}",
           f"Source name: {value(track.get('name'))}",
           f"Horizontal display CRS: {value(local_crs)}",
           f"Vertical reference: {value(metadata.get('vertical_reference'))}",
           f"Display layer: {value(metadata.get('data_layer'))}"]
    points=track.get('points')
    if isinstance(points,list):lines.append(f"Displayed navigation points: {len(points)}")
    provenance=metadata.get('provenance')
    if isinstance(provenance,str) and provenance.strip():lines.append(f"Details: {provenance.strip()}")
    lines.append('Display geometry and navigation may be reduced; this does not change the source file.')
    return '\n'.join(lines)
