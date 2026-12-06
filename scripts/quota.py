"""查看知乎开放平台剩余额度（不耗额度）。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from try_analyze_lib import zhihu  # noqa: E402

for i in zhihu("/api/v1/quota"):
    print(i["APIName"], i["RemainingQuota"], "/", i["TotalQuota"])
