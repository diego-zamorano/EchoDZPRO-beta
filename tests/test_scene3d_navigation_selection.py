import numpy as np
import os
import pytest
from echodzpro.domain import Axis,NativeCoordinates,Profile,SourceIdentity
from echodzpro.scene3d.navigation_selection import trace_for_hit


def profile(xs,ys):
    n=len(xs)
    return Profile(source=SourceIdentity('a'*64,'test'),modality='Seismics',amplitudes=np.ones((2,n)),
        record_ids=np.arange(n),amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(2.),'ms')],
        coordinates=NativeCoordinates(np.array(xs,dtype=float),np.array(ys,dtype=float),x_unit='m',y_unit='m'))


def scene(points,positions,segments):
    return {'origin_lon':None,'local_origin_xy':[0,0],
        'tracks':[{'entry_id':'a','points':[[x,y,0] for x,y in points],
                   'positions':positions,'segments':segments}]}


def hit(cell,sub,x,y):return {'cell':cell,'sub':sub,'xy':[x,y]}


def test_original_trace_resolved_inside_decimated_segment():
    p=profile(range(11),[0]*11);s=scene([(0,0),(10,0)],[0,10],[[0,2]])
    assert trace_for_hit(p,None,s,'a',hit(0,0,7.1,0))==7
    assert trace_for_hit(p,None,s,'a',hit(0,1,7,0)) is None
    assert trace_for_hit(p,None,s,'a',hit(0,0,7,4)) is None
    long_profile=profile([0,100000],[0,0]);long_scene=scene([(0,0),(100000,0)],[0,1],[[0,2]])
    assert trace_for_hit(long_profile,None,long_scene,'a',hit(0,0,50000,100)) is None


def test_disconnected_tracks_and_singleton_follow_vtk_cell_order():
    p=profile([0,1,np.nan,5,6],[0,0,np.nan,0,0])
    s=scene([(0,0),(1,0),(5,0),(6,0)],[0,1,3,4],[[0,2],[2,4]])
    assert trace_for_hit(p,None,s,'a',hit(1,0,5.9,0))==4
    assert trace_for_hit(p,None,s,'a',hit(0,0,5.9,0)) is None
    single=scene([(0,0),(1,0),(6,0)],[0,1,4],[[0,2],[2,3]])
    assert trace_for_hit(p,None,single,'a',hit(0,0,6,0))==4
    assert trace_for_hit(p,None,single,'a',hit(1,0,1,0))==1


def test_ambiguous_or_bad_payload_does_not_guess():
    p=profile([0,1,2,1,0],[0]*5);s=scene([(0,0),(0,0)],[0,4],[[0,2]])
    assert trace_for_hit(p,None,s,'a',hit(0,0,0,0)) is None
    nearby=profile([0,0],[0,0]);duplicate=scene([(0,0),(0,0)],[0,1],[[0,2]])
    assert trace_for_hit(nearby,None,duplicate,'a',hit(0,0,0,0)) is None
    assert trace_for_hit(p,None,s,'a',{'cell':0,'sub':0,'xy':[float('nan'),0]}) is None
    del s['tracks'][0]['positions']
    assert trace_for_hit(p,None,s,'a',hit(0,0,0,0)) is None


def test_curtain_triangle_resolves_only_unique_contiguous_endpoints():
    p=profile(range(11),[0]*11)
    s=scene([(0,0),(5,0),(10,0)],[0,5,10],[[0,3]])
    selection={'kind':'curtain','xy':[7.1,0.], 'ends':[[5.,0.],[10.,0.]]}
    assert trace_for_hit(p,None,s,'a',selection)==7
    selection['ends']=[[5.,0.],[9.,0.]]
    assert trace_for_hit(p,None,s,'a',selection) is None
    selection['ends']=[[0.,0.],[10.,0.]];s['tracks'][0]['segments']=[[0,1],[1,3]]
    assert trace_for_hit(p,None,s,'a',selection) is None
    loop=scene([(0,0),(5,0),(0,0),(10,0)],[0,5,6,10],[[0,4]])
    assert trace_for_hit(p,None,loop,'a',selection) is None
    line={'kind':'line','xy':[7.1,0.], 'ends':[[5.,0.],[10.,0.]]}
    assert trace_for_hit(p,None,scene([(0,0),(5,0),(10,0)],[0,5,10],[[0,3]]),'a',line) is None


@pytest.mark.parametrize('kind',['curtain','line'])
def test_curtain_trace_provenance_resolves_repeated_xy_without_crossing_gap(kind):
    p=profile([0,1,2,1,0],[0]*5)
    s=scene([(0,0),(1,0),(2,0),(1,0),(0,0)],list(range(5)),[[0,5]])
    h={'kind':kind,'xy':[1.2,0.], 'ends':[[1.,0.],[2.,0.]],'traces':[3,2]}
    assert trace_for_hit(p,None,s,'a',{k:v for k,v in h.items() if k!='traces'}) is None
    assert trace_for_hit(p,None,s,'a',h)==3
    h['traces']=[4,2]
    assert trace_for_hit(p,None,s,'a',h) is None
    h['traces']=[3,2];s['tracks'][0]['segments']=[[0,3],[3,5]]
    assert trace_for_hit(p,None,s,'a',h) is None


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_RSD') and os.getenv('ECHODZPRO_TEST_TXT')),
                    reason='Real RSD and seismic profiles required')
def test_real_sonar_and_seismic_exact_navigation_endpoints(tmp_path):
    import hashlib
    from pathlib import Path
    from echodzpro.domain.profile import Modality
    from echodzpro.projects import Entry
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.scene3d.launch import _payload
    paths=[Path(os.environ['ECHODZPRO_TEST_RSD']),Path(os.environ['ECHODZPRO_TEST_TXT'])]
    def digest(p):
        with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(p) for p in paths]
    project=import_rsd(paths[0],cache_directory=tmp_path).project
    sonar=next(e for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    seismic=Entry.create('seismic',paths[1],read_bubbles_txt(paths[1],cache_directory=tmp_path).profile)
    for entry in (sonar,seismic):
        p=entry.profile;reference='EPSG:4326'
        s=_payload([entry],{p.source:reference},entry.id)
        track=s['tracks'][0];segments=track['segments']
        cells=[r for r in segments if r[1]-r[0]==1]+[r for r in segments if r[1]-r[0]>1]
        index=next(i for i,(a,b) in enumerate(cells) if b-a>2)
        a,b=cells[index]
        # Real recordings can repeat the same GPS position for adjacent
        # pings. Those hits must remain unresolved, not guessed. Search for an
        # unambiguous endpoint instead of assuming the midpoint is unique.
        exact=[]
        for sub in np.linspace(0,b-a-2,min(500,b-a-1),dtype=int):
            point=track['points'][a+sub][:2]
            selected=trace_for_hit(p,reference,s,entry.id,hit(index,int(sub),*point))
            if selected is not None:
                assert selected==track['positions'][a+sub]
                exact.append(selected);break
        assert exact
        # Explicit source indices disambiguate separate visits to the same XY.
        resolved=[]
        for j in np.linspace(a,b-2,min(100,b-a-1),dtype=int):
            point=track['points'][j][:2]
            ends=[point,track['points'][j+1][:2]]
            traces=track['positions'][j:j+2]
            selected=trace_for_hit(p,reference,s,entry.id,{'kind':'curtain','xy':point,'ends':ends,'traces':traces})
            if selected is not None:
                resolved.append((j,selected));break
        assert resolved and resolved[0][1]==track['positions'][resolved[0][0]]
    assert [digest(p) for p in paths]==before
