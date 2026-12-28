"""Modality icons and neutral selector styling."""

MODALITY_ICONS={
    'Seismics':'modality_seismic', 'Traditional':'modality_traditional',
    'ClearVu':'modality_clearvu', 'SideVu':'modality_sidevu',
    'GPR':'modality_gpr', 'Airborne radar':'modality_airborne',
}


def modality_icon(modality):
    from .icons import tool_icon
    return tool_icon(MODALITY_ICONS.get(str(modality),''))


def style_recording_selector(combo):
    """Keep the recording name on a white background for every modality."""
    combo.setStyleSheet(
        'QComboBox#fileSelector { background-color: #ffffff; color: #202833; '
        'border: 1px solid #cfd4dc; border-radius: 3px; padding: 2px 5px; }'
        'QComboBox#fileSelector QAbstractItemView { background-color: #ffffff; color: #202833; }')


def set_modality_indicator(combo,modality):
    """Identify the active modality while retaining native neutral styling."""
    name=str(modality) if modality is not None else ''
    combo.setProperty('activeModality',name)
    combo.setStyleSheet('')
