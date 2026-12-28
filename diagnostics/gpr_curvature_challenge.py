"""Compare two experimental continuity costs, not a production picker."""
import inspect
import numpy as np
import echodzpro.picking.radar_reflector as tracker


def candidate(penalty):
    source = inspect.getsource(tracker.track)
    old = 'transitions = score[:, None] - .12 * shifts ** 2'
    assert old in source, 'Update this diagnostic when the tracker changes.'
    scope = dict(tracker.__dict__)
    exec(source.replace(old, f'transitions = score[:, None] - {penalty} * shifts ** 2'), scope)
    return scope['track']


def main():
    j = np.arange(121)
    rows = np.arange(160)[:, None]
    truth = 50 + np.rint(16*np.exp(-((j-60)/35)**2)).astype(int)
    competitor = np.full(len(j), 50)
    def wave(center):
        q = (rows-center[None,:])/1.4
        return (1-2*q*q)*np.exp(-q*q)
    data = wave(truth) + .8*wave(competitor) + np.random.default_rng(3).normal(0,.04,(160,len(j)))
    valid = np.ones_like(data, dtype=bool)
    anchors = [(0, int(truth[0])), (120, int(truth[-1]))]
    for penalty in (.12, .4):
        values = candidate(penalty)(data,valid,j,anchors,96,.25,11,None)
        good = np.isfinite(values)
        error = np.abs(values[good]-truth[good])
        print('penalty',penalty,'coverage',int(good.sum()),'p90_samples',float(np.quantile(error,.9)))


if __name__ == '__main__':
    main()
