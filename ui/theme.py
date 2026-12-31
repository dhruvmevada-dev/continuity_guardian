"""The few styles that Streamlit's theme settings cannot express."""

import streamlit as st

_CSS = """
<style>
.block-container {max-width: 1360px; padding-top: 5rem; padding-bottom: 4rem;}
[data-testid="stMetric"] {background: #121923; border-radius: 10px;}
[data-testid="stImage"] img {border-radius: 6px;}
/* Finding list: full-width, left-aligned rows instead of centred buttons. */
.st-key-finding_list button {justify-content: flex-start; text-align: left; padding: .6rem .8rem;}
.st-key-finding_list button > div {justify-content: flex-start; width: 100%;}
.st-key-finding_list button[kind="secondary"] {background: transparent; border-color: transparent;}
.st-key-finding_list button[kind="secondary"]:hover {background: #18212C;}
.st-key-finding_list button[kind="primary"] {background: #18212C; border-color: #5B8DEF; color: #E8EDF3;}
.st-key-finding_list p {overflow: hidden; text-overflow: ellipsis;}

/* Live scan view */
.cg-stages {display: flex; flex-wrap: wrap; gap: .5rem 2rem; list-style: none; margin: 0 !important; padding: 0 !important;}
.cg-stages li {display: flex; align-items: center; gap: .5rem; margin: 0 !important; padding: 0 !important; color: #98A5B3;}
.cg-stages .dot {width: 10px; height: 10px; border-radius: 50%; border: 2px solid #3A4A5E;}
.cg-stages .done .dot {background: #57AB7A; border-color: #57AB7A;}
.cg-stages .active {color: #E8EDF3; font-weight: 600;}
.cg-stages .active .dot {background: #5B8DEF; border-color: #5B8DEF; animation: cg-pulse 1.8s ease-out infinite;}
.cg-scan {display: grid; grid-template-columns: 1fr 1fr; gap: 1rem;}
.cg-frame {position: relative; margin: 0; overflow: hidden; border-radius: 10px; border: 1px solid #2F4260;
  background: #18212C; box-shadow: 0 0 28px rgba(91, 141, 239, .14);}
.cg-frame img {display: block; width: 100%; max-height: 46vh; object-fit: contain;}
.cg-frame figcaption {position: absolute; left: 10px; top: 10px; padding: 2px 10px; border-radius: 6px;
  background: rgba(11, 15, 20, .78); color: #E8EDF3; font-size: .85rem;}
.cg-empty {aspect-ratio: 16 / 9; background: linear-gradient(100deg, #121923 35%, #22303F 50%, #121923 65%);
  background-size: 250% 100%; animation: cg-shimmer 1.6s linear infinite;}
.cg-beam {position: absolute; inset: 0; animation: cg-sweep 3.2s ease-in-out infinite alternate;
  background: linear-gradient(90deg, transparent 78%, rgba(91, 141, 239, .38) 99.6%, #B9D0FF 99.7%);}
.cg-moment {margin-top: .7rem; color: #98A5B3; text-align: center;}
.cg-progress {height: 10px; border-radius: 5px; background: #18212C; overflow: hidden;}
.cg-fill {height: 100%; border-radius: 5px; transition: width .8s ease;
  background: linear-gradient(100deg, #3F6FD0 30%, #9CC0FF 50%, #3F6FD0 70%); background-size: 250% 100%;
  animation: cg-shimmer 1.8s linear infinite;}
.cg-stats {display: flex; flex-wrap: wrap; gap: .5rem 2.5rem;}
.cg-stats b {display: block; font-size: 1.2rem; font-weight: 600; font-variant-numeric: tabular-nums;}
.cg-stats span {color: #98A5B3; font-size: .85rem;}
.cg-found {list-style: none; margin: 0 !important; padding: 0 !important;}
.cg-found li {margin: 0 0 .5rem !important; padding: 0 !important; color: #C3CCD6; animation: cg-arrive .5s ease-out;}
.cg-found li b {color: #E8EDF3; margin-right: .4rem;}
.cg-found li span {display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: .6rem;}
.cg-critical {background: #E5534B;}
.cg-minor {background: #D9A13B;}
@keyframes cg-pulse {from {box-shadow: 0 0 0 0 rgba(91, 141, 239, .55);} to {box-shadow: 0 0 0 9px rgba(91, 141, 239, 0);}}
@keyframes cg-shimmer {from {background-position: 125% 0;} to {background-position: -125% 0;}}
@keyframes cg-sweep {from {transform: translateX(-100%);} to {transform: translateX(0);}}
@keyframes cg-arrive {from {opacity: 0; transform: translateY(6px);} to {opacity: 1; transform: none;}}
@media (max-width: 640px) {.cg-scan {grid-template-columns: 1fr;}}
@media (prefers-reduced-motion: reduce) {
  .cg-beam {display: none;}
  .cg-stages .dot, .cg-empty, .cg-fill, .cg-found li {animation: none !important;}
}
</style>
"""


def apply_theme() -> None:
    st.html(_CSS)
