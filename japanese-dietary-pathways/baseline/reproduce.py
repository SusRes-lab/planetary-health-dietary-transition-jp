"""Rebuild main Figures 1–2, supplementary Figures 1 and 7, and Tables 1–3 and 10."""
import argparse
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
from scripts import figure1, figure2, supplement

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='Directory for PDFs and CSVs')
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    figure1.render(out)
    with matplotlib.rc_context({'font.family':'DejaVu Sans','font.size':7,'axes.linewidth':.5,
                               'xtick.major.width':.5,'ytick.major.width':.5,'legend.frameon':False}):
        figure2.render(out)
        supplement.render(out)
        supplement.notes(out)

if __name__=='__main__':
    main()
