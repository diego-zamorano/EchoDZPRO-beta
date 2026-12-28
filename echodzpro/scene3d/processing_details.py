"""Human-readable labels for existing, visible processing layers."""


def describe_layers(layers):
    from echodzpro.ui.qt_processing import ProcessingPanel
    return [f'{layer.id}: {ProcessingPanel.layer_label(layer)}'[:256] for layer in layers]
