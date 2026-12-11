from __future__ import annotations

from typing import List

from .aicare import AiCareSource
from .base import BaseSource
from .capht import CAPHTSource
from .chanpyon import ChanpyonSource
from .chpt import ChanghuaPTSource
from .hnl import HNLSource
from .lta_empower import LTAEmpowerSource
from .nfapt import NFAPTSource
from .nkt import NKTTaiwanSource
from .pmr_pt import TAPMRPTCuratedSource
from .sfaa_at import SFAAAssistiveSource
from .somategrity import SomategritySource
from .str_health import STRHealthSource
from .stroke import StrokeSocietySource
from .tad import TADTaiwanSource
from .taei import TAEISource
from .tagg import TAGGSource
from .taipeipt import TaipeiPTSource
from .tapedpmr import TAPEDPMRSource
from .tcpt import TaichungPTSource
from .tifar import TIFARSource
from .tlpta import TLPTASource
from .tmds import TMDSSource
from .tmsa import TMSASource
from .tnpt import TainanPTSource
from .tpta import TPTASource


def get_all_sources() -> List[BaseSource]:
    return [
        # 全國與地方物理治療公會／學會（北中南＋全國）
        NFAPTSource(),
        TPTASource(),
        TLPTASource(),
        TaipeiPTSource(),
        TaichungPTSource(),
        ChanghuaPTSource(),
        TainanPTSource(),
        # 台灣指標 PT 實戰、貼紮與國際認證開課機構
        LTAEmpowerSource(),
        TIFARSource(),
        STRHealthSource(),
        TMSASource(),
        SomategritySource(),
        AiCareSource(),
        HNLSource(),
        NKTTaiwanSource(),
        ChanpyonSource(),
        # 四大專科、輔具、高齡與跨專業復健學會
        CAPHTSource(),
        SFAAAssistiveSource(),
        TAPMRPTCuratedSource(),
        TAPEDPMRSource(),
        TAEISource(),
        StrokeSocietySource(),
        TMDSSource(),
        TAGGSource(),
        TADTaiwanSource(),
    ]
