"""
Signal Engine for Traffic Light Strategy.
Computes GREEN / YELLOW / RED signals for a short strangle position
based on distance-to-strike, premium change, and option delta.
"""

from typing import Optional


class SignalEngine:
    """Evaluates the health of a short strangle and returns a traffic-light signal."""

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    def calculate_signal(
        self,
        spot_price: float,
        call_strike: float,
        put_strike: float,
        call_entry_premium: float,
        put_entry_premium: float,
        call_current_mark: float,
        put_current_mark: float,
        call_delta,
        put_delta,
        yellow_distance_pct: float = 0.02,
        yellow_delta_threshold: float = 0.30,
        yellow_premium_increase: float = 0.20,
        red_delta_threshold: float = 0.45,
        red_premium_increase: float = 1.00,
    ) -> dict:
        """
        Evaluate a short strangle position and return a signal dict.

        Parameters
        ----------
        spot_price            : Current underlying spot price.
        call_strike           : Strike price of the short call.
        put_strike            : Strike price of the short put.
        call_entry_premium    : Premium collected when the call was sold.
        put_entry_premium     : Premium collected when the put was sold.
        call_current_mark     : Current mark price of the call.
        put_current_mark      : Current mark price of the put.
        call_delta            : Current call delta (may be None).
        put_delta             : Current put delta (may be None).
        yellow_distance_pct   : Distance threshold (fraction) to trigger YELLOW.
        yellow_delta_threshold: Absolute delta threshold to trigger YELLOW.
        yellow_premium_increase: Fractional premium increase to trigger YELLOW.
        red_delta_threshold   : Absolute delta threshold to trigger RED.
        red_premium_increase  : Fractional premium increase to trigger RED.

        Returns
        -------
        dict with signal, score, per-leg signals, reasons, PnL, and distance info.
        """
        # --- Sanitise inputs ------------------------------------------------
        call_delta = float(call_delta) if call_delta is not None else 0.0
        put_delta = float(put_delta) if put_delta is not None else 0.0
        call_entry_premium = float(call_entry_premium) if call_entry_premium else 0.0
        put_entry_premium = float(put_entry_premium) if put_entry_premium else 0.0
        call_current_mark = float(call_current_mark) if call_current_mark else 0.0
        put_current_mark = float(put_current_mark) if put_current_mark else 0.0
        spot_price = float(spot_price) if spot_price else 0.0
        call_strike = float(call_strike) if call_strike else 0.0
        put_strike = float(put_strike) if put_strike else 0.0

        # --- 1. Distances ---------------------------------------------------
        call_distance_pct = (
            (call_strike - spot_price) / call_strike if call_strike > 0 else 0.0
        )
        put_distance_pct = (
            (spot_price - put_strike) / put_strike if put_strike > 0 else 0.0
        )

        # --- 2. PnL ---------------------------------------------------------
        call_pnl = call_entry_premium - call_current_mark
        put_pnl = put_entry_premium - put_current_mark
        total_pnl = call_pnl + put_pnl
        total_entry = call_entry_premium + put_entry_premium
        pnl_pct = (total_pnl / total_entry * 100) if total_entry > 0 else 0.0

        # --- 3. Decay -------------------------------------------------------
        call_decay_pct = (
            (call_entry_premium - call_current_mark) / call_entry_premium
            if call_entry_premium > 0
            else 0.0
        )
        put_decay_pct = (
            (put_entry_premium - put_current_mark) / put_entry_premium
            if put_entry_premium > 0
            else 0.0
        )

        # --- 4. RED conditions ----------------------------------------------
        red_reasons = []
        call_red = False
        put_red = False

        if call_strike > 0 and spot_price > call_strike:
            red_reasons.append("Spot breached call strike")
            call_red = True

        if put_strike > 0 and spot_price < put_strike:
            red_reasons.append("Spot breached put strike")
            put_red = True

        if (
            call_entry_premium > 0
            and call_current_mark >= call_entry_premium * (1 + red_premium_increase)
        ):
            red_reasons.append(
                "Call premium doubled (mark={:.4f}, entry={:.4f})".format(
                    call_current_mark, call_entry_premium
                )
            )
            call_red = True

        if (
            put_entry_premium > 0
            and put_current_mark >= put_entry_premium * (1 + red_premium_increase)
        ):
            red_reasons.append(
                "Put premium doubled (mark={:.4f}, entry={:.4f})".format(
                    put_current_mark, put_entry_premium
                )
            )
            put_red = True

        if abs(call_delta) >= red_delta_threshold:
            red_reasons.append(
                "Call delta too high (|delta|={:.3f} >= {})".format(
                    abs(call_delta), red_delta_threshold
                )
            )
            call_red = True

        if abs(put_delta) >= red_delta_threshold:
            red_reasons.append(
                "Put delta too high (|delta|={:.3f} >= {})".format(
                    abs(put_delta), red_delta_threshold
                )
            )
            put_red = True

        is_red = bool(red_reasons)

        # --- 5. YELLOW conditions -------------------------------------------
        yellow_reasons = []
        call_yellow = False
        put_yellow = False

        if not is_red:
            if 0 <= call_distance_pct <= yellow_distance_pct:
                yellow_reasons.append(
                    "Spot within {:.0f}% of call strike (dist={:.2f}%)".format(
                        yellow_distance_pct * 100, call_distance_pct * 100
                    )
                )
                call_yellow = True

            if 0 <= put_distance_pct <= yellow_distance_pct:
                yellow_reasons.append(
                    "Spot within {:.0f}% of put strike (dist={:.2f}%)".format(
                        yellow_distance_pct * 100, put_distance_pct * 100
                    )
                )
                put_yellow = True

            if (
                call_entry_premium > 0
                and call_current_mark > call_entry_premium * (1 + yellow_premium_increase)
            ):
                yellow_reasons.append(
                    "Call premium increased >{:.0f}% (mark={:.4f}, entry={:.4f})".format(
                        yellow_premium_increase * 100, call_current_mark, call_entry_premium
                    )
                )
                call_yellow = True

            if (
                put_entry_premium > 0
                and put_current_mark > put_entry_premium * (1 + yellow_premium_increase)
            ):
                yellow_reasons.append(
                    "Put premium increased >{:.0f}% (mark={:.4f}, entry={:.4f})".format(
                        yellow_premium_increase * 100, put_current_mark, put_entry_premium
                    )
                )
                put_yellow = True

            if abs(call_delta) >= yellow_delta_threshold:
                yellow_reasons.append(
                    "Call delta elevated (|delta|={:.3f} >= {})".format(
                        abs(call_delta), yellow_delta_threshold
                    )
                )
                call_yellow = True

            if abs(put_delta) >= yellow_delta_threshold:
                yellow_reasons.append(
                    "Put delta elevated (|delta|={:.3f} >= {})".format(
                        abs(put_delta), yellow_delta_threshold
                    )
                )
                put_yellow = True

        is_yellow = bool(yellow_reasons)

        # --- 6. Overall signal ----------------------------------------------
        if is_red:
            overall_signal = "RED"
            reasons = red_reasons
        elif is_yellow:
            overall_signal = "YELLOW"
            reasons = yellow_reasons
        else:
            overall_signal = "GREEN"
            reasons = []
            if put_strike <= spot_price <= call_strike:
                reasons.append("Spot is safely between strikes")
            if call_decay_pct >= 0.30 and put_decay_pct >= 0.30:
                reasons.append(
                    "Both legs decayed >=30% (call={:.1f}%, put={:.1f}%)".format(
                        call_decay_pct * 100, put_decay_pct * 100
                    )
                )
            if abs(call_delta) < 0.25 and abs(put_delta) < 0.25:
                reasons.append(
                    "Both deltas low (call|delta|={:.3f}, put|delta|={:.3f})".format(
                        abs(call_delta), abs(put_delta)
                    )
                )

        # --- 7. Score -------------------------------------------------------
        signal_score = self.calculate_score(
            spot_price=spot_price,
            call_strike=call_strike,
            put_strike=put_strike,
            call_entry=call_entry_premium,
            put_entry=put_entry_premium,
            call_current=call_current_mark,
            put_current=put_current_mark,
            call_delta=call_delta,
            put_delta=put_delta,
        )

        # --- 8. Per-leg signals ---------------------------------------------
        if call_red:
            call_signal = "RED"
        elif call_yellow:
            call_signal = "YELLOW"
        else:
            call_signal = "GREEN"

        if put_red:
            put_signal = "RED"
        elif put_yellow:
            put_signal = "YELLOW"
        else:
            put_signal = "GREEN"

        return {
            "signal": overall_signal,
            "signal_score": round(signal_score, 2),
            "call_signal": call_signal,
            "put_signal": put_signal,
            "reasons": reasons,
            "call_pnl": round(call_pnl, 6),
            "put_pnl": round(put_pnl, 6),
            "total_pnl": round(total_pnl, 6),
            "pnl_pct": round(pnl_pct, 4),
            "call_decay_pct": round(call_decay_pct, 4),
            "put_decay_pct": round(put_decay_pct, 4),
            "distance_to_call_strike_pct": round(call_distance_pct * 100, 4),
            "distance_to_put_strike_pct": round(put_distance_pct * 100, 4),
        }

    def calculate_score(
        self,
        spot_price: float,
        call_strike: float,
        put_strike: float,
        call_entry: float,
        put_entry: float,
        call_current: float,
        put_current: float,
        call_delta: float,
        put_delta: float,
    ) -> float:
        """
        Compute a health score in [0, 100] for the short strangle.

        Higher scores indicate a healthier (safer) position.

        Breakdown
        ---------
        Distance component : 40 pts max (how far spot is from nearest strike)
        Decay component    : 40 pts max (how much premium has decayed)
        Delta component    : 20 pts max (how low the absolute deltas are)
        """
        # -- Distance component (40 pts) -------------------------------------
        dist_to_call = (
            max(0.0, (call_strike - spot_price) / call_strike)
            if call_strike > 0
            else 0.0
        )
        dist_to_put = (
            max(0.0, (spot_price - put_strike) / put_strike)
            if put_strike > 0
            else 0.0
        )
        nearest_dist = min(dist_to_call, dist_to_put)
        # 10% distance = full 40 pts; linear below that
        distance_score = min(40.0, nearest_dist * 100 * 40 / 10)

        # -- Decay component (40 pts) ----------------------------------------
        call_decay = (
            max(0.0, min(1.0, (call_entry - call_current) / call_entry))
            if call_entry > 0
            else 0.0
        )
        put_decay = (
            max(0.0, min(1.0, (put_entry - put_current) / put_entry))
            if put_entry > 0
            else 0.0
        )
        avg_decay = (call_decay + put_decay) / 2
        decay_score = min(40.0, avg_decay * 40)

        # -- Delta component (20 pts) ----------------------------------------
        avg_delta = (abs(call_delta) + abs(put_delta)) / 2
        delta_score = max(0.0, min(20.0, (1 - avg_delta / 0.5) * 20))

        total = distance_score + decay_score + delta_score
        return max(0.0, min(100.0, total))

    # ------------------------------------------------------------------ #
    #  Strike selection helpers                                            #
    # ------------------------------------------------------------------ #

    def get_atm_strike(self, spot: float, strikes: list) -> float:
        """
        Return the strike in *strikes* closest to *spot*.

        Falls back to *spot* itself when the list is empty.
        """
        if not strikes:
            return spot
        return min(strikes, key=lambda s: abs(float(s) - float(spot)))

    def get_otm_call_strike(self, atm: float, strikes: list, n: int) -> float:
        """
        Return the *n*-th strike strictly above *atm* in *strikes*.

        If fewer than *n* strikes exist above *atm*, return the highest
        available strike.  Falls back to *atm* when no strikes exist above.
        """
        if not strikes:
            return atm
        sorted_strikes = sorted(float(s) for s in strikes)
        above = [s for s in sorted_strikes if s > float(atm)]
        if not above:
            return atm
        # n is 1-based; clamp to available range
        idx = min(n - 1, len(above) - 1)
        return above[idx]

    def get_otm_put_strike(self, atm: float, strikes: list, n: int) -> float:
        """
        Return the *n*-th strike strictly below *atm* in *strikes*.

        If fewer than *n* strikes exist below *atm*, return the lowest
        available strike.  Falls back to *atm* when no strikes exist below.
        """
        if not strikes:
            return atm
        sorted_strikes = sorted((float(s) for s in strikes), reverse=True)
        below = [s for s in sorted_strikes if s < float(atm)]
        if not below:
            return atm
        idx = min(n - 1, len(below) - 1)
        return below[idx]
