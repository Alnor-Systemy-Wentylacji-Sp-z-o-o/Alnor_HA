"""Native HA fan feedback tests using actual property implementations."""
import ast
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

REPOSITORY = Path(__file__).resolve().parents[1]
ROOT = REPOSITORY / "custom_components/alnor_brdg_discovery"
from pyalnor import modes
helper = vars(modes)
namespace = {**helper, 'effective_mode': helper['effective_mode'], 'time': time, 'Any': Any}
tree = ast.parse((ROOT / 'fan.py').read_text(encoding='utf-8'))
constants = [node for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id != 'PARALLEL_UPDATES' for t in node.targets)]
fan = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'AlnorVmdFan')
properties = [n for n in fan.body if isinstance(n, ast.FunctionDef) and n.name in ('_mode', 'is_on', 'percentage', 'preset_mode', 'extra_state_attributes')]
cls = ast.ClassDef(name='Fan', bases=[], keywords=[], body=properties, decorator_list=[])
exec(compile(ast.fix_missing_locations(ast.Module(body=constants+[cls], type_ignores=[])), 'fan.py', 'exec'), namespace)
obj = namespace['Fan']()
obj.uid = 2
obj._optimistic_mode = None
obj._last_read_mode = None
obj._transition_until = 0
obj.coordinator = SimpleNamespace(data={'devices':{2:{}}})
for actual, expected, percent, preset in [(0,0,0,'manual'),(1,2,33,'manual'),(2,3,67,'manual'),(3,4,100,'manual'),(11,2,33,'manual'),(12,3,67,'manual'),(13,4,100,'manual'),(21,1,None,'away'),(23,7,None,'boost'),(24,5,None,'auto')]:
    obj.coordinator.data['devices'][2] = {'actual_mode':actual, 'requested_mode':None, 'timer_remaining':7}
    assert obj._mode == expected
    assert obj.percentage == percent
    assert obj.preset_mode == preset
    assert obj.is_on == (actual != 0)
    assert obj.extra_state_attributes['remaining_time_minutes'] == (7 if actual in (11,12,13) else None)
obj.coordinator.data['devices'][2] = {'actual_mode':12, 'requested_mode':5}
assert obj._mode == 3  # Actual timed medium beats stale cached Auto.
obj._optimistic_mode = 4
assert obj._mode == 4  # Immediate UI feedback remains available.
obj._optimistic_mode = None
obj.coordinator.data['devices'][2] = {'requested_mode':5}
assert obj._mode == 5
obj.coordinator.data['devices'][2] = {'requested_mode':255}
assert obj.is_on is None
select_tree = ast.parse((ROOT / 'select.py').read_text(encoding='utf-8'))
selector = next(n for n in select_tree.body if isinstance(n, ast.ClassDef) and n.name == 'AlnorVmdModeSelect')
method = next(n for n in selector.body if isinstance(n, ast.FunctionDef) and n.name == 'current_option')
namespace['VALUE_TO_MODE'] = {0:'off',1:'away',2:'low',3:'medium',4:'high',5:'auto',7:'boost'}
cls = ast.ClassDef(name='Selector', bases=[], keywords=[], body=[method], decorator_list=[])
exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), 'select.py', 'exec'), namespace)
select = namespace['Selector']()
select.uid = 2
select._optimistic_option = None
select.coordinator = obj.coordinator
obj.coordinator.data['devices'][2] = {'actual_mode':1}
assert select.current_option == 'low'
select._optimistic_option = 'auto'
assert select.current_option == 'auto'
print('Native mode feedback: actual/requested mapping, timed speeds, presets and optimistic state passed')

# A new requested mode must not release optimistic feedback while VMD lags.
confirmed = helper['mode_confirmed']
assert not confirmed({'actual_mode':1, 'requested_mode':4}, 4)
assert not confirmed({'requested_mode':4}, 4)
assert not confirmed({'actual_mode':13, 'requested_mode':4}, 4)
assert confirmed({'actual_mode':3, 'requested_mode':4}, 4)
assert confirmed({'actual_mode':24}, 5)

# Exercise both confirmation loops: first read is stale, second confirms.
import asyncio
for filename, classname, methodname, optimistic, argument in [
    ('fan.py', 'AlnorVmdFan', '_async_confirm_mode', '_optimistic_mode', 4),
    ('select.py', 'AlnorVmdModeSelect', '_async_confirm_option', '_optimistic_option', 'high'),
]:
    tree = ast.parse((ROOT / filename).read_text(encoding='utf-8'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == classname)
    method = next(n for n in cls.body if isinstance(n, ast.AsyncFunctionDef) and n.name == methodname)
    async def check(confirm_at):
        waits = []
        writes = []
        async def sleep(delay):
            waits.append(delay)
        async def refresh():
            assert getattr(target, optimistic) == argument
            target.coordinator.data['devices'][2]['actual_mode'] = 3 if len(waits) == confirm_at else 1
        target = SimpleNamespace(uid=2, _confirm_task=None, _transition_until=20,
            coordinator=SimpleNamespace(data={'devices':{2:{'actual_mode':1,'requested_mode':4}}}, async_request_refresh=refresh),
            async_write_ha_state=lambda: writes.append(True))
        setattr(target, optimistic, argument)
        scope = {'asyncio':SimpleNamespace(sleep=sleep, current_task=asyncio.current_task, CancelledError=asyncio.CancelledError),
                 'mode_confirmed':confirmed, 'MODE_TO_VALUE':{'high':4}}
        exec(compile(ast.Module(body=[method],type_ignores=[]), filename, 'exec'), scope)
        await scope[methodname](target, argument)
        assert sum(waits) == (5 if confirm_at == 2 else 45)
        assert getattr(target, optimistic) is None
        assert len(writes) == 1
    asyncio.run(check(2))
    asyncio.run(check(99))
print('Optimistic hold: both control paths retain selection until device confirmation or timeout')

# Seven-button strip uses the same mode setter as the native fan controls.
fan_tree = ast.parse((ROOT / 'fan.py').read_text(encoding='utf-8'))
fan_class = next(n for n in fan_tree.body if isinstance(n, ast.ClassDef) and n.name == 'AlnorVmdFan')
seven_method = next(n for n in fan_class.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'async_set_operating_mode')
class ValidationError(ValueError):
    def __init__(self, *args, **kwargs):
        self.translation_key = kwargs.get('translation_key')
        super().__init__(*args)
namespace['ServiceValidationError'] = ValidationError
namespace['DOMAIN'] = 'alnor_brdg_discovery'
exec(compile(ast.Module(body=[seven_method],type_ignores=[]), 'fan.py', 'exec'), namespace)
async def check_seven_modes():
    written = []
    async def set_mode(mode):
        written.append(mode)
    target = SimpleNamespace(_async_set_mode=set_mode)
    for mode in ('off','away','low','medium','high','auto','boost'):
        await namespace['async_set_operating_mode'](target, mode)
    assert written == [0,1,2,3,4,5,7]
    try:
        await namespace['async_set_operating_mode'](target, 'invalid')
    except ValueError:
        pass
    else:
        raise AssertionError('Unknown mode must be rejected')
    assert len(written) == 7
asyncio.run(check_seven_modes())
print('Seven-button commands preserve native mode setter and reject invalid modes')
