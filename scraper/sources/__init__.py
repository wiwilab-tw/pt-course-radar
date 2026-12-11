from __future__ import annotations

from typing import List

from .aicare import AiCareSource
from .balanspine import BalanSpineSource
from .base import BaseSource
from .capht import CAPHTSource
from .chanpyon import ChanpyonSource
from .chpt import ChanghuaPTSource
from .cmtat import CMTATSource
from .community import CommunitySubmittedSource
from .dynamictape import DynamicTapeSource
from .fm_taiwan import FMTaiwanSource
from .hnl import HNLSource
from .hong_heart import HongHeartSource
from .ipba import IPBASource
from .lta_empower import LTAEmpowerSource
from .maso import MovementHealth360Source
from .movement_pilates import MovementPilatesSource
from .newtaipeipt import NewTaipeiPTSource
from .nfapt import NFAPTSource
from .nkt import NKTTaiwanSource
from .pmr_pt import TAPMRPTCuratedSource
from .pt_org_api import HualienPTSource, KaohsiungPTSource, YilanPTSource
from .sfaa_at import SFAAAssistiveSource
from .smartcare_pilates import SmartCarePilatesSource
from .somategrity import SomategritySource
from .stark import StarkFasciaSource
from .str_health import STRHealthSource
from .stroke import StrokeSocietySource
from .tad import TADTaiwanSource
from .taei import TAEISource
from .tagg import TAGGSource
from .taipeipt import TaipeiPTSource
from .tapedpmr import TAPEDPMRSource
from .taspt import TASPTSource
from .tatha import TATHASource
from .tcpt import TaichungPTSource
from .tifar import TIFARSource
from .tlpta import TLPTASource
from .tmds import TMDSSource
from .tmed import TMEDSource
from .tmsa import TMSASource
from .tnpt import TainanPTSource
from .tpta import TPTASource


def get_all_sources() -> List[BaseSource]:
    return [
        # 全國與地方物理治療公會／學會（北中南東＋全國）
        TPTASource(),
        NFAPTSource(),
        TLPTASource(),
        TASPTSource(),
        TaipeiPTSource(),
        NewTaipeiPTSource(),
        TaichungPTSource(),
        ChanghuaPTSource(),
        TainanPTSource(),
        KaohsiungPTSource(),
        YilanPTSource(),
        HualienPTSource(),
        # 台灣指標 PT 實戰、徒手、筋膜、側彎、皮拉提斯與國際認證開課機構
        LTAEmpowerSource(),
        FMTaiwanSource(),
        MovementHealth360Source(),
        IPBASource(),
        DynamicTapeSource(),
        TATHASource(),
        StarkFasciaSource(),
        HongHeartSource(),
        CMTATSource(),
        BalanSpineSource(),
        MovementPilatesSource(),
        SmartCarePilatesSource(),
        TIFARSource(),
        STRHealthSource(),
        TMSASource(),
        SomategritySource(),
        AiCareSource(),
        HNLSource(),
        NKTTaiwanSource(),
        ChanpyonSource(),
        # 四大專科、輔具、高齡長照與跨專業復健學會
        CAPHTSource(),
        TMEDSource(),
        SFAAAssistiveSource(),
        TAPMRPTCuratedSource(),
        TAPEDPMRSource(),
        TAEISource(),
        StrokeSocietySource(),
        TMDSSource(),
        TAGGSource(),
        TADTaiwanSource(),
        # 社群熱心投稿（自動讀取 GitHub approved 標籤課程）
        CommunitySubmittedSource(),
    ]
