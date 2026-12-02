"""Run buoy_line_detector_v11 on QGIS 4.2.2 headless + render result map."""
import os, sys, json, time, traceback, datetime
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

BASE = r"D:\01_Projects\Qgis_debug\_validation\buoy_release"
SCRIPT = os.path.join(BASE, "build", "payload", "buoy_line_detector_v11.py")
RASTER = os.path.join(BASE, "sample.tif")
SHOT = os.path.join(BASE, "shots"); os.makedirs(SHOT, exist_ok=True)
WORK = os.path.join(BASE, "run_out", "buoy_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
os.makedirs(WORK, exist_ok=True)
LOG = os.path.join(BASE, "run_buoy_q4_log.txt")
lines = []
def L(m):
    lines.append(str(m)); print(m, flush=True)
    with open(LOG, "w", encoding="utf-8") as fh: fh.write("\n".join(lines))

from qgis.core import (Qgis, QgsApplication, QgsProcessingFeedback,
                       QgsProcessingProvider)
L(f"QGIS {Qgis.QGIS_VERSION}  buoy v11 run")
QgsApplication.setPrefixPath(os.environ.get("QGIS_PREFIX_PATH", ""), True)
qgs = QgsApplication([], True); qgs.initQgis()
sys.path.append(os.path.join(os.environ["QGIS_PREFIX_PATH"], "python", "plugins"))
from processing.core.Processing import Processing
Processing.initialize()
import processing

import importlib.util
spec = importlib.util.spec_from_file_location("bld_v11", SCRIPT)
mod = importlib.util.module_from_spec(spec)
sys.modules["bld_v11"] = mod
spec.loader.exec_module(mod)
L("module loaded; v8 base + engine v3 resolved OK")

class BuoyProvider(QgsProcessingProvider):
    def id(self): return "buoytest"
    def name(self): return "Buoy test"
    def loadAlgorithms(self):
        self.addAlgorithm(mod.BuoyLineDetectorV11())

_PROV = BuoyProvider()
QgsApplication.processingRegistry().addProvider(_PROV)
algs = [a.id() for a in _PROV.algorithms()]
L(f"algorithms: {algs}")

class Fb(QgsProcessingFeedback):
    def pushInfo(self, m): L("  " + str(m))
    def pushWarning(self, m): L("CẢNH BÁO: " + str(m))
    def pushCommandInfo(self, m): pass
    def pushDebugInfo(self, m): pass
    def reportError(self, m, fatalError=False): L("LỖI: " + str(m))
    def setProgress(self, p):
        s = getattr(self, "_p", -10)
        if p - s >= 10:
            self._p = p; L(f"PROGRESS {p:.0f}")

pts = os.path.join(WORK, "detected_points.gpkg")
lns = os.path.join(WORK, "detected_lines.gpkg")
params = {
    "INPUT": RASTER,
    "TOP_PERCENTILE": 98.2, "TILE_PERCENTILE": 97.8, "MIN_BRIGHTNESS": 82.0,
    "MIN_SCORE": 6.0, "CLUSTER_DILATE": 55, "ROW_TOLERANCE": 6.0,
    "MAX_RESIDUAL": 4.0, "MAX_GAP": 90.0, "MIN_POINTS": 6, "MIN_LENGTH": 80.0,
    "MIN_CONFIDENCE": 0.35, "WATER_MASK": True, "SNAP_POINTS": False,
    "OUTPUT_POINTS": pts, "OUTPUT_LINES": lns,
}
L("params: " + json.dumps(params, default=str))
t0 = time.time()
try:
    res = processing.run("buoytest:buoy_line_detector_v11", params, feedback=Fb())
    L(f"=== DONE in {time.time()-t0:.0f}s ===  {json.dumps(res, default=str)}")
except Exception:
    L("EXCEPTION:\n" + traceback.format_exc()); qgs.exitQgis(); sys.exit(1)

# map render
try:
    from qgis.core import (QgsRasterLayer, QgsVectorLayer, QgsMapSettings,
                           QgsMapRendererParallelJob, QgsSingleSymbolRenderer,
                           QgsMarkerSymbol, QgsLineSymbol)
    from qgis.PyQt.QtCore import QSize, QEventLoop
    from qgis.PyQt.QtGui import QColor
    rl = QgsRasterLayer(RASTER, "sample")
    pl = QgsVectorLayer(pts, "points", "ogr")
    ll = QgsVectorLayer(lns, "lines", "ogr")
    L(f"points={pl.featureCount()} lines={ll.featureCount()}")
    pl.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": "255,60,0,255", "size": "1.4",
         "outline_style": "no"})))
    ll.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple(
        {"color": "0,200,255,255", "line_width": "0.5"})))
    ms = QgsMapSettings(); ms.setLayers([pl, ll, rl])
    ms.setDestinationCrs(rl.crs()); ms.setExtent(rl.extent())
    ms.setOutputSize(QSize(1600, 1200)); ms.setBackgroundColor(QColor(255, 255, 255))
    job = QgsMapRendererParallelJob(ms); job.start()
    loop = QEventLoop(); job.finished.connect(loop.quit); loop.exec()
    outp = os.path.join(SHOT, "q4_buoy_result_map.png"); job.renderedImage().save(outp)
    L(f"map {outp} ({os.path.getsize(outp)})")

    # zoom crop on a dense area (top-left quarter)
    ext = rl.extent()
    from qgis.core import QgsRectangle
    cx, cy = ext.center().x(), ext.center().y()
    w, h = ext.width() * 0.28, ext.height() * 0.28
    ms.setExtent(QgsRectangle(cx - w, cy - h, cx + w, cy + h))
    ms.setOutputSize(QSize(1400, 1400))
    job2 = QgsMapRendererParallelJob(ms); job2.start()
    loop2 = QEventLoop(); job2.finished.connect(loop2.quit); loop2.exec()
    outp2 = os.path.join(SHOT, "q4_buoy_result_zoom.png"); job2.renderedImage().save(outp2)
    L(f"zoom {outp2} ({os.path.getsize(outp2)})")
except Exception:
    L("MAP EXC:\n" + traceback.format_exc())

qgs.exitQgis()
L("ALL DONE")
