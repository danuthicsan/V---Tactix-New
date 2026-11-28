import mss
import numpy as np
from rapidocr_onnxruntime import RapidOCR

class ValorantVision1080p:
    KNOWN_MAPS = {
        "HAVEN", "CORRODE", "BIND", "SUNSET", "ABYSS", "LOTUS", "SUMMIT",
        "ASCENT", "SPLIT", "ICEBOX", "BREEZE", "FRACTURE", "PEARL"
    }
    KNOWN_AGENTS = {
        "ASTRA", "BREACH", "BRIMSTONE", "CHAMBER", "CLOVE", "CYPHER", "DEADLOCK",
        "FADE", "GEKKO", "HARBOR", "ISO", "JETT", "KAY/O", "KILLJOY", "NEON",
        "OMEN", "PHOENIX", "RAZE", "REYNA", "SAGE", "SKYE", "SOVA", "TEJO",
        "VIPER", "VYSE", "WAYLAY", "YORU"
    }

    REGIONS = {
        "map_banner": {"top": 45, "left": 45, "width": 360, "height": 95},
        "phase_banner": {"top": 120, "left": 710, "width": 500, "height": 90},
        "agent_hud": {"top": 880, "left": 40, "width": 320, "height": 160},
        "scoreboard": {"top": 230, "left": 480, "width": 960, "height": 580}
    }

    def __init__(self):
        self.ocr = RapidOCR()
        self.sct = mss.mss()
        self.state = {
            "map": "HAVEN",
            "agent": "Sova",
            "is_buy_phase": True,
            "kda": [0, 0, 0],
            "first_bloods": 0,
            "hs_pct": 24,
            "tips": []
        }

    def _read_region(self, region_key: str) -> list[str]:
        box = self.REGIONS[region_key]
        img = np.array(self.sct.grab(box))[:, :, :3]
        result, _ = self.ocr(img)
        if not result:
            return []
        return [line[1].upper().strip() for line in result if line[2] > 0.65]

    def scan_tick(self) -> dict:
        for text in self._read_region("map_banner"):
            for m in self.KNOWN_MAPS:
                if m in text:
                    self.state["map"] = m

        phase_texts = " ".join(self._read_region("phase_banner"))
        self.state["is_buy_phase"] = ("BUY PHASE" in phase_texts or "MATCH POINT" in phase_texts)

        for text in self._read_region("agent_hud"):
            for ag in self.KNOWN_AGENTS:
                if ag in text:
                    self.state["agent"] = ag.title()

        sb_texts = self._read_region("scoreboard")
        if any("FIRST BLOOD" in t or "ECON" in t for t in sb_texts):
            self._evaluate_performance(sb_texts)

        return self.state

    def _evaluate_performance(self, sb_texts: list[str]):
        tips = []
        nums = [int(t) for t in sb_texts if t.isdigit()]
        if len(nums) >= 4:
            k, d, a, fb = nums[0], max(1, nums[1]), nums[2], nums[3]
            self.state["kda"] = [k, nums[1], a]
            self.state["first_bloods"] = fb

            if fb == 0 and d >= 4:
                tips.append(("⚡ ENTRY", "0 FB • Wait for initiator util before peeking"))
            elif fb >= 2:
                tips.append(("🔥 OPENER", f"{fb} FB • Rotate angle—enemies will pre-aim"))

            if (k / d) < 0.8 and a < 2:
                tips.append(("🛡️ TRADE", "Low assists • Swing within 1s of duelist"))
            elif (k / d) >= 1.3:
                tips.append(("🎯 ANCHOR", "High K/D • Play anti-flash & stay alive"))

        if self.state["hs_pct"] < 20:
            tips.append(("⊕ X-HAIR", "Pre-aim head level at box edges; 2-shot burst"))

        self.state["tips"] = tips[:3]
