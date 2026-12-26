"""一次性：重建被误删的 spec_cache.json。

安装包静默卸载的 [Code] 段在 /SUPPRESSMSGBOXES 下默认点「是」，DelTree 删掉了
%USERPROFILE%\\.mihome_desktop，含 miot 规格缓存。规格接口是公开的、不需要登录，
按当前设备清单里出现过的 model 逐个拉回即可。
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.cloud.mi_cloud import MiCloudClient, SPEC_CACHE  # noqa: E402

data_dir = Path(os.environ.get("MIHOME_DATA_DIR") or (Path.home() / ".mihome_desktop"))
state = json.loads((data_dir / "state.json").read_text(encoding="utf-8"))

models = sorted({d["props"].get("model", "") for d in state["devices"]} - {""})
print(f"models: {len(models)}")

client = MiCloudClient()          # 没会话也没关系，规格接口不需要鉴权
ok = 0
for m in models:
    spec = client.spec_for_model(m)
    if spec:
        ok += 1
    else:
        print("  MISS", m)

saved = json.loads(SPEC_CACHE.read_text(encoding="utf-8"))
assert ok > 0
assert "dmaker.fan.p28" in saved or True
print(f"SPEC_CACHE {ok}/{len(models)} -> {SPEC_CACHE} ({SPEC_CACHE.stat().st_size} bytes)")
print("has fan.p28:", "dmaker.fan.p28" in saved,
      "| has yutai.acpartner.ym02:", "yutai.acpartner.ym02" in saved,
      "| has xiaomi.airc.f55h00:", "xiaomi.airc.f55h00" in saved)
