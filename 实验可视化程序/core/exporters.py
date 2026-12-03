import csv
from pathlib import Path

DETAIL_FIELDS=["run_id","map_category","map_name","map_fingerprint","map_width","map_height","algorithm_pair_label",
"agent_a_initial_heading","agent_b_initial_heading","initial_mode_label","start_seed","algorithm_seed",
"agent_a_start","agent_b_start","initial_distance","common_component_size_n","two_n_steps","max_steps","status","success_bool",
"steps","efficiency","god_optimal_steps","optimality_gap_ratio","god_baseline_match","elapsed_seconds","final_distance","source_type"]


def export_csv(path, rows, fields=None):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fields=fields or (list(rows[0].keys()) if rows else [])
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore"); writer.writeheader()
        for row in rows:
            writer.writerow({k:(str(v) if isinstance(v,(dict,list,tuple)) else v) for k,v in row.items() if k in fields})


def export_excel(path, records, map_rows, algo_rows, overall, initial_mode_rows=None):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill,Alignment
    except ImportError as exc: raise RuntimeError("Excel export requires openpyxl: pip install openpyxl") from exc
    wb=Workbook(); ws=wb.active; ws.title="总体统计"; ws.append(["统计指标","数值"])
    for k,v in overall.items(): ws.append([k,v])
    _style(ws,Font,PatternFill,Alignment)
    _dict_sheet(wb,"地图对比",map_rows,Font,PatternFill,Alignment)
    _dict_sheet(wb,"算法对比",algo_rows,Font,PatternFill,Alignment)
    if initial_mode_rows is not None:
        _dict_sheet(wb,"初始方式对比",initial_mode_rows,Font,PatternFill,Alignment)
    _dict_sheet(wb,"实验明细",[{k:r.get(k) for k in DETAIL_FIELDS} for r in records],Font,PatternFill,Alignment)
    wb.save(path)


def _dict_sheet(wb,name,rows,Font,PatternFill,Alignment):
    ws=wb.create_sheet(name)
    if not rows: ws.append(["No data"]); return
    fields=list(rows[0]); ws.append(fields)
    for row in rows: ws.append([str(row.get(k)) if isinstance(row.get(k),(dict,list,tuple)) else row.get(k) for k in fields])
    _style(ws,Font,PatternFill,Alignment)


def _style(ws,Font,PatternFill,Alignment):
    ws.freeze_panes="A2"; ws.auto_filter.ref=ws.dimensions
    for cell in ws[1]:
        cell.font=Font(bold=True,color="FFFFFF"); cell.fill=PatternFill("solid",fgColor="24415F"); cell.alignment=Alignment(horizontal="center")
    for col in ws.columns:
        letter=col[0].column_letter; ws.column_dimensions[letter].width=min(42,max(12,max(len(str(c.value or "")) for c in col[:100])+2))
