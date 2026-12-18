"""Exercise v5 validation and a localized recovery without using real case truth."""
import json
from copy import deepcopy
from pathlib import Path

from driver import HERE, InvalidIdentifier, dump, previous, ref, request_segment, verify_segment


class ScriptedResponses:
    def __init__(self, replies):
        self.replies=iter(replies)
        self.calls=[]

    def chat(self, stage, messages):
        self.calls.append((stage,messages[-1]['content']))
        return {'finish_reason':'stop','message':{'content':json.dumps(next(self.replies))}}

    @staticmethod
    def clean(value):
        return value


def test(folder: Path):
    folder.mkdir()
    lock=folder/'accepted_skeleton.json'
    passed=folder/'already_passed_segment.json'
    dump(lock,{'test':'frozen skeleton'})
    dump(passed,{'test':'prior valid segment'})
    physical={'fixture-a':'fixture only','fixture-b':'fixture only'}
    registry={'fixture-ref':{}}
    steps=[{'id':'S2','label':'pin','base':['fixture-a'],'moving':['fixture-b']}]
    row={'id':'S2','prim':'pin_insertion','operation':'Place synthetic pin','mate':None,'direction':None,'pose':None,
         'gamma':None,'refs':{'prim':['fixture-ref'],'B_M':[],'F':[],'Theta':[],'Gamma':[]},
         'base_parts':['fixture-a'],'moving_parts':['fixture-b']}
    valid={'version':previous.VERSION,'rows':[row]}
    invalid=deepcopy(valid); invalid['rows'][0]['moving_parts']=['incorrect-id']
    invalid_ref=deepcopy(valid); invalid_ref['rows'][0]['refs']['prim']=['incorrect-ref']
    for fixture in (invalid,invalid_ref):
        try:
            verify_segment(fixture,steps,physical,registry)
        except InvalidIdentifier:
            pass
        else:
            raise AssertionError('Unregistered ID accepted')
    client=ScriptedResponses([invalid,valid])
    before=[ref(p) for p in (lock,passed)]
    reg_path=folder/'registry.json'; dump(reg_path,{'physical':physical,'evidence':registry})
    query=previous.rules(reg_path,physical,registry)
    recovery=request_segment(client,[],query,'fixture_segment',steps,physical,registry,folder,[0],[lock,passed])
    assert recovery==valid and [c[0] for c in client.calls]==['fixture_segment']*2
    assert 'incorrect-id' in client.calls[-1][1] and 'fixture-b' in client.calls[-1][1] and 'fixture-ref' in client.calls[-1][1]
    assert [ref(p) for p in (lock,passed)]==before
    dump(folder/'result.json',{'passed':True,'scripted_provider':True,'rejected':['unregistered part ID','unregistered evidence ID'],
                              'unchanged':before,'scoped_calls':len(client.calls)})


if __name__=='__main__':
    test(HERE/'static_fixture')
