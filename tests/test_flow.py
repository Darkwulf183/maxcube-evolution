import sys, types, asyncio
import os
import pathlib
import sys

_HERE = pathlib.Path(__file__).resolve().parent
PKG = str(_HERE.parent)
sys.path.insert(0, str(_HERE))
if os.environ.get("MAXCUBE_API_PATH"):
    sys.path.insert(0, os.environ["MAXCUBE_API_PATH"])
def mod(n,**a):
    m=types.ModuleType(n); m.__dict__.update(a); sys.modules[n]=m; return m
class ConfigFlow:
    def __init_subclass__(cls, **kw): pass
    def async_show_form(self, **kw): return {"type":"form",**kw}
    def async_create_entry(self, **kw): return {"type":"create_entry",**kw}
    async def async_set_unique_id(self, uid): self.uid=uid
    def _abort_if_unique_id_configured(self): pass
mod("voluptuous", Schema=lambda x:x, Required=lambda k,default=None:k, In=lambda c:c, All=lambda *a:a, Coerce=lambda t:t, Range=lambda **k:k)
mod("homeassistant"); mod("homeassistant.config_entries", ConfigFlow=ConfigFlow, OptionsFlow=object)
sys.modules["homeassistant"].config_entries=sys.modules["homeassistant.config_entries"]
mod("homeassistant.const", CONF_HOST="host", CONF_PORT="port")
sys.path.insert(0,PKG)
import importlib
mod("custom_components").__path__=[PKG+"/custom_components"]
mod("custom_components.maxcube_evolution").__path__=[PKG+"/custom_components/maxcube_evolution"]
disc=importlib.import_module("custom_components.maxcube_evolution.discovery")
D=disc.CubeDescriptor("10.0.0.5","Cube","KEQ1234567")
cf=importlib.import_module("custom_components.maxcube_evolution.config_flow")
cf.discover=lambda: [D]
class Hass:
    async def async_add_executor_job(self, fn, *a): return fn(*a)
def boom(h,p): raise OSError("refused")
f=cf.MaxcubeEvolutionConfigFlow(); f.hass=Hass()
r=asyncio.run(f.async_step_user()); assert r["step_id"]=="user" and "KEQ1234567" in r["data_schema"]["choice"]
f._check=boom
r=asyncio.run(f.async_step_user({"choice":"KEQ1234567"}))
assert r["type"]=="form" and r["errors"]=={"base":"cannot_connect"}, r
print("ok: unreachable discovered cube -> cannot_connect form")
f._check=lambda h,p: None
r=asyncio.run(f.async_step_user({"choice":"KEQ1234567"}))
assert r["type"]=="create_entry" and r["data"]["cube_serial"]=="KEQ1234567", r
print("ok: reachable cube -> entry created")
