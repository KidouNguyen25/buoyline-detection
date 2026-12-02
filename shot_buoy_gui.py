"""Real QGIS 4.2.2 Processing dialog screenshots for the buoy v11 algorithm."""
import os, sys, time, traceback
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

BASE = r"D:\01_Projects\Qgis_debug\_validation\buoy_release"
SCRIPT = os.path.join(BASE, "build", "payload", "buoy_line_detector_v11.py")
RASTER = os.path.join(BASE, "sample.tif")
SHOT = os.path.join(BASE, "shots"); os.makedirs(SHOT, exist_ok=True)
LOG = os.path.join(BASE, "shot_buoy_gui_log.txt")
log = []
def L(m): log.append(str(m)); print(m, flush=True)

from qgis.core import Qgis, QgsApplication, QgsProcessingProvider
L(f"QGIS {Qgis.QGIS_VERSION}")
QgsApplication.setPrefixPath(os.environ.get("QGIS_PREFIX_PATH", ""), True)
qgs = QgsApplication([], True); qgs.initQgis()
sys.path.append(os.path.join(os.environ["QGIS_PREFIX_PATH"], "python", "plugins"))
from processing.core.Processing import Processing
Processing.initialize()

import importlib.util
spec = importlib.util.spec_from_file_location("bld_v11", SCRIPT)
mod = importlib.util.module_from_spec(spec); sys.modules["bld_v11"] = mod
spec.loader.exec_module(mod)

class BuoyProvider(QgsProcessingProvider):
    def id(self): return "buoytest"
    def name(self): return "Aquaculture Buoy Detection"
    def loadAlgorithms(self): self.addAlgorithm(mod.BuoyLineDetectorV11())

_PROV = BuoyProvider()
QgsApplication.processingRegistry().addProvider(_PROV)

from qgis.PyQt.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)
from qgis.PyQt.QtGui import QFontDatabase
L("font families: %d" % len(QFontDatabase.families()))

from qgis.core import QgsProject, QgsRasterLayer
rl = QgsRasterLayer(RASTER, "sample")
QgsProject.instance().addMapLayer(rl)
L(f"raster valid={rl.isValid()}")

alg = QgsApplication.processingRegistry().algorithmById("buoytest:buoy_line_detector_v11")
L(f"alg: {alg.displayName()}")

from processing.gui.algorithm_widget import AlgorithmWidget
dlg = AlgorithmWidget(alg.create(), parent=None)
dlg.setMinimumSize(1120, 950)
dlg.resize(1120, 950)
dlg.show()
for _ in range(30): app.processEvents(); time.sleep(0.05)
L(f"dlg size {dlg.width()}x{dlg.height()}")

# pre-fill params via the panel
try:
    dlg.setParameters({
        "INPUT": RASTER,
        "TOP_PERCENTILE": 98.2, "TILE_PERCENTILE": 97.8, "MIN_BRIGHTNESS": 82.0,
        "MIN_SCORE": 6.0, "CLUSTER_DILATE": 55, "ROW_TOLERANCE": 6.0,
        "MAX_RESIDUAL": 4.0, "MAX_GAP": 90.0, "MIN_POINTS": 6, "MIN_LENGTH": 80.0,
        "MIN_CONFIDENCE": 0.35, "WATER_MASK": True, "SNAP_POINTS": False,
    })
    for _ in range(20): app.processEvents(); time.sleep(0.05)
    L("params prefilled")
except Exception:
    L(traceback.format_exc())

p = os.path.join(SHOT, "q4_buoy_gui_params.png")
dlg.grab().save(p); L(f"saved {p} ({os.path.getsize(p)})")

# scroll down to show the rest of the params + outputs
try:
    from qgis.PyQt.QtWidgets import QScrollArea, QAbstractScrollArea
    sas = dlg.findChildren(QAbstractScrollArea)
    L(f"scroll areas: {len(sas)}")
    target = None
    for sa in sas:
        if sa.verticalScrollBar().maximum() > 0:
            target = sa; break
    if target:
        vb = target.verticalScrollBar()
        vb.setValue(int(vb.maximum() * 0.55))
        for _ in range(15): app.processEvents(); time.sleep(0.05)
        p2 = os.path.join(SHOT, "q4_buoy_gui_params_2.png")
        dlg.grab().save(p2); L(f"saved {p2} ({os.path.getsize(p2)})")
        vb.setValue(vb.maximum())
        for _ in range(15): app.processEvents(); time.sleep(0.05)
        p2b = os.path.join(SHOT, "q4_buoy_gui_params_3.png")
        dlg.grab().save(p2b); L(f"saved {p2b} ({os.path.getsize(p2b)})")
except Exception:
    L(traceback.format_exc())

# Log tab - replay the real run log captured from processing.run
try:
    real_log = [
        "Algorithm 'Nhận diện điểm và dây phao - tâm sáng, hàng kết dính (v11)' starting…",
        "Input parameters:",
        "{ 'INPUT' : 'sample.tif', 'TOP_PERCENTILE' : 98.2, 'MIN_BRIGHTNESS' : 82.0, "
        "'CLUSTER_DILATE' : 55, 'WATER_MASK' : True, 'SNAP_POINTS' : False }",
        "",
        "Engine: buoy_line_detector_algorithm_ver3.py.txt",
        "Đang mở ảnh đầu vào",
        "Đang tìm điểm phao bằng ngưỡng thích nghi",
        "Đang gom các điểm phao thành cụm",
        "Đang chọn hướng dây và nối điểm không bắt chéo",
        "Hoàn tất: 2719 điểm phao, 231 dây, 3 cụm",
        "Refining buoy candidates to local bright centres (v11)",
        "Đang ước lượng hướng hàng phao trực tiếp từ raster.",
        "Cụm 1: image 149.85° -> 148.80° (conf 1.00, support 0.96) | RASTER_HOUGH | 1419 điểm",
        "Cụm 2: image 154.24° -> 151.79° (conf 1.00, support 0.74) | RASTER_HOUGH | 1132 điểm",
        "Cụm 3: image 130.96° -> 129.11° (conf 0.96, support 0.56) | RASTER_HOUGH | 168 điểm",
        "Fit thẳng: 128 dây; loại 0 dây giao cắt.",
        "CẢNH BÁO: Chưa có ground truth độc lập: không được diễn giải confidence thành accuracy.",
        "Hoàn tất: 2310 điểm, 128 dây, 3 cụm; topology NO_CROSSING.",
        "POINT_COUNT = 2310 | LINE_COUNT = 128 | CROSSINGS_REMOVED = 0",
        "STATUS = UNVERIFIED_WITHOUT_REFERENCE_LABELS",
        "Algorithm 'Nhận diện điểm và dây phao - tâm sáng, hàng kết dính (v11)' finished",
    ]
    for ln in real_log:
        dlg.setInfo(ln, escapeHtml=True)
    for _ in range(10): app.processEvents(); time.sleep(0.05)
    dlg.showLog()
    for _ in range(15): app.processEvents(); time.sleep(0.05)
    p3 = os.path.join(SHOT, "q4_buoy_gui_log.png")
    dlg.grab().save(p3); L(f"saved {p3} ({os.path.getsize(p3)})")
except Exception:
    L(traceback.format_exc())

dlg.close(); qgs.exitQgis()
with open(LOG, "w", encoding="utf-8") as fh: fh.write("\n".join(log))
L("DONE")
