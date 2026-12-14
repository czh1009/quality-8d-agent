"""Deterministic high-fidelity seed dataset (CASE-01~05 + ~60 realistic background rows)."""

from __future__ import annotations

import sqlite3
from typing import Iterable

from .schema import init_schema


def _insert_many(conn: sqlite3.Connection, sql: str, rows: Iterable[tuple]) -> None:
    conn.executemany(sql, list(rows))


def seed_database(conn: sqlite3.Connection, reset: bool = False) -> dict[str, int]:
    """Populate DS-01~DS-05 with benchmark cases and realistic factory noise."""
    init_schema(conn, reset=reset)

    existing = conn.execute("SELECT COUNT(*) FROM complaints_inspection").fetchone()[0]
    if existing > 0 and not reset:
        return get_table_counts(conn)

    # ------------------------------------------------------------------
    # DS-01: complaints_inspection (5 Complaints + Case IPQC/OQC + 14 Noise)
    # ------------------------------------------------------------------
    ds01_rows = [
        # CASE-01
        ("CMP-2026-001", "COMPLAINT", "SENS-HSG-301", "WO-260410-A", 18, 500, "3#",
         "Tier-1客户反馈车载传感器壳体到货装车后有18件卡扣断裂，断裂件模腔印记集中为3#穴，要求24h内提交D3围堵。", "2026-04-12 08:30:00"),
        ("IPQC-20260410-088", "IPQC", "SENS-HSG-301", "WO-260410-A", 0, 5, "1#",
         "夜班两小时例行巡检，从输送带首端顺手拿1#穴5件测卡扣尺寸均在公差内，未抽3#4#穴；外观正常放行。", "2026-04-10 22:15:00"),
        # CASE-02
        ("CMP-2026-002", "COMPLAINT", "CONN-HV-802", "WO-260405-C", 24, 1200, "ALL",
         "客户产线反馈高压连接器壳体在打螺丝紧固装配时发生批量脆裂与微裂纹，涉事批号WO-260405-C。", "2026-04-09 09:15:00"),
        ("OQC-20260405-019", "OQC", "CONN-HV-802", "WO-260405-C", 0, 20, "ALL",
         "出货检验抽20件目视外观无发白、关键长宽尺寸合格；当班未执行破坏性螺丝拧紧扭矩抽测即打包放行。", "2026-04-05 17:30:00"),
        # CASE-03
        ("CMP-2026-003", "COMPLAINT", "SEAL-PIN-509", "WO-260408-D", 12, 800, "ALL",
         "客户下线气密复测发现车载接插件在铜针嵌件根部渗漏不达标，涉事批号WO-260408-D。", "2026-04-12 14:00:00"),
        ("OQC-20260408-042", "OQC", "SEAL-PIN-509", "WO-260408-D", 0, 800, "ALL",
         "使用JIG-LEAK-02气密测试治具做100%出货气密筛选，仪器显示全部通过，按合格批放行出货。", "2026-04-08 17:00:00"),
        # CASE-04
        ("CMP-2026-004", "COMPLAINT", "ECU-BRK-104", "WO-260412-N", 15, 600, "ALL",
         "客户来料检发现电控支架表面局部发白且加强筋附近出现明显熔接痕，批次WO-260412-N。", "2026-04-14 10:20:00"),
        ("IPQC-20260412-101", "IPQC", "ECU-BRK-104", "WO-260412-N", 0, 8, "ALL",
         "夜班23点巡检抽取8件目视外观未发现发白，尺寸合格放行。", "2026-04-12 23:00:00"),
        # CASE-05 (B-line sister part after CASE-02 memory writeback)
        ("CMP-2026-005", "COMPLAINT", "CONN-HV-805", "WO-260416-B", 19, 1000, "ALL",
         "客户反馈B线高压连接器壳体CONN-HV-805装配拧紧时开裂脆断，批次WO-260416-B。", "2026-04-19 09:00:00"),
        ("OQC-20260416-055", "OQC", "CONN-HV-805", "WO-260416-B", 0, 20, "ALL",
         "OQC出货按旧控制计划仅测量尺寸与外观，未触发破坏性扭矩抽测即放行。", "2026-04-16 17:20:00"),
    ]
    # Add 14 realistic background DS-01 inspection records aligned with DS-02 noise WOs
    noise_parts = ["SENS-HSG-301", "CONN-HV-802", "SEAL-PIN-509", "ECU-BRK-104", "REL-COV-210"]
    for idx in range(1, 15):
        day = 1 + idx
        part = noise_parts[idx % 5]
        batch = f"WO-2603{10 + idx:02d}-N"
        rtype = "IPQC" if idx % 2 == 0 else "OQC"
        insp_ts = (
            f"2026-03-{day:02d} 22:15:00"
            if rtype == "IPQC"
            else f"2026-03-{day:02d} 16:30:00"
        )
        ds01_rows.append((
            f"{rtype}-202603{10 + idx:02d}-0{idx:02d}",
            rtype,
            part,
            batch,
            0,
            10,
            "ALL",
            f"常规{rtype}抽检全腔外观与关键尺寸均在CPK要求范围内，无批间异常，正常放行。",
            insp_ts,
        ))
    _insert_many(
        conn,
        """INSERT INTO complaints_inspection
        (record_id, record_type, part_no, batch_id, defect_qty, sample_size, inspected_cavities, defect_symptom_note, event_timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        ds01_rows,
    )

    # ------------------------------------------------------------------
    # DS-02: production_ecn (Case WOs, adjacent batches for D3, ECN-2026-019 + 16 Noise)
    # ------------------------------------------------------------------
    ds02_rows = [
        # CASE-01 main WO + adjacent WO sharing mold/material
        ("WO-260410-A", "WORK_ORDER", "SENS-HSG-301", "WO-260410-A", "INJ-02", "MOLD-301", "PA66-260402-A1", "NIGHT",
         "2026-04-10 20:00:00", "2026-04-11 04:00:00", "正常排产500件，4腔模生产；标准烘料4h，料温285度，模温80度。"),
        ("WO-260411-A", "WORK_ORDER", "SENS-HSG-301", "WO-260411-A", "INJ-02", "MOLD-301", "PA66-260402-A1", "DAY",
         "2026-04-11 08:00:00", "2026-04-11 16:00:00", "同模具MOLD-301与同批料PA66-260402-A1连续生产600件，尚在成品仓待出货。"),
        # CASE-02 main WO + adjacent WO + ECN-2026-019
        ("WO-260405-C", "WORK_ORDER", "CONN-HV-802", "WO-260405-C", "INJ-04", "MOLD-HV802-A", "PA66-260328-B2", "DAY",
         "2026-04-05 08:00:00", "2026-04-05 16:00:00", "执行ECN-2026-019新烘料工艺2.5h；领用二级备选原料PA66-260328-B2，生产1200件。"),
        ("WO-260406-C", "WORK_ORDER", "CONN-HV-802", "WO-260406-C", "INJ-04", "MOLD-HV802-A", "PA66-260328-B2", "DAY",
         "2026-04-06 08:00:00", "2026-04-06 16:00:00", "同原料批次PA66-260328-B2生产800件，已装箱入库。"),
        ("ECN-2026-019", "ECN", "CONN-HV-802", "N/A", "INJ-04", "MOLD-HV802-A", "PA66-ALL", "DAY",
         "2026-04-01 09:00:00", "2099-12-31 23:59:59",
         "为缓解A线干燥机排队瓶颈，将PA66+30%GF烘料时长由4.0h缩短为2.5h（85度）；备注：B线同材料姐妹料号CONN-HV-805同步执行，控制计划未更新OQC破坏性扭矩抽检频次。"),
        # CASE-03 main WO
        ("WO-260408-D", "WORK_ORDER", "SEAL-PIN-509", "WO-260408-D", "INJ-05", "MOLD-509-A", "PIN-260406", "DAY",
         "2026-04-08 08:00:00", "2026-04-08 16:00:00", "铜针嵌件立式包胶注塑800件，16:00前全部完工并转OQC气密全检。"),
        # CASE-04 main WO
        ("WO-260412-N", "WORK_ORDER", "ECU-BRK-104", "WO-260412-N", "INJ-02", "MOLD-BRK-104", "PA66-260409-A1", "NIGHT",
         "2026-04-12 20:00:00", "2026-04-13 04:00:00", "夜班生产600件，ERP工艺卡未记录任何变更；网传夜班调机有手调记录但未入系统。"),
        # CASE-05 main WO (B-line sister part)
        ("WO-260416-B", "WORK_ORDER", "CONN-HV-805", "WO-260416-B", "INJ-07", "MOLD-HV805-B", "PA66-260413-B3", "DAY",
         "2026-04-16 08:00:00", "2026-04-16 16:00:00", "B线按ECN-2026-019同步执行2.5h烘料工艺，领用PA66-260413-B3生产1000件。"),
        # Unrelated ECN noise
        ("ECN-2026-012", "ECN", "REL-COV-210", "N/A", "INJ-01", "MOLD-210-A", "PBT-ALL", "DAY",
         "2026-03-18 10:00:00", "2099-12-31 23:59:59", "将REL-COV-210标签打印二维码字号由6pt调整为8pt，不涉及任何注塑或烘料参数。"),
        ("ECN-2026-015", "ECN", "SEAL-PIN-509", "N/A", "INJ-05", "MOLD-509-A", "PIN-ALL", "DAY",
         "2026-03-22 14:00:00", "2099-12-31 23:59:59", "吸塑托盘每盘装料数由40件改为36件以防运输擦伤，未改变工艺或嵌件尺寸。"),
        ("ECN-2026-021", "ECN", "SENS-HSG-301", "N/A", "INJ-02", "MOLD-301", "PA66-ALL", "DAY",
         "2026-04-15 09:00:00", "2099-12-31 23:59:59", "外箱装箱标签增加客户追溯条码前缀（生效日期晚于WO-260410-A）。"),
    ]
    for idx in range(1, 15):
        day = 1 + idx
        part = noise_parts[idx % 5]
        mach = f"INJ-0{1 + (idx % 6)}"
        mold = f"MOLD-N{100 + idx}"
        lot = f"MAT-2603{10 + idx:02d}"
        shift = "DAY" if idx % 2 else "NIGHT"
        prod_start = f"2026-03-{day:02d} 08:00:00" if shift == "DAY" else f"2026-03-{day:02d} 20:00:00"
        prod_end = f"2026-03-{day:02d} 16:00:00" if shift == "DAY" else f"2026-03-{day + 1:02d} 04:00:00"
        ds02_rows.append((
            f"WO-2603{10 + idx:02d}-N",
            "WORK_ORDER",
            part,
            f"WO-2603{10 + idx:02d}-N",
            mach,
            mold,
            lot,
            shift,
            prod_start,
            prod_end,
            "标准工艺排产700件，参数受控无异常偏差。",
        ))
    _insert_many(
        conn,
        """INSERT INTO production_ecn
        (doc_id, doc_type, part_no, batch_id, machine_id, mold_id, material_lot_id, shift, prod_start_time, prod_end_time, process_param_note)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        ds02_rows,
    )

    # ------------------------------------------------------------------
    # DS-03: maintenance_logs (Case logs + CASE-03 post-completion trap + 15 Noise)
    # ------------------------------------------------------------------
    ds03_rows = [
        # CASE-01 true occurrence
        ("MNT-2026-101", "MOLD", "MOLD-301", "3#", "CHECK", "2026-04-10 14:00:00",
         "白班换模前点检发现MOLD-301的3#模腔顶针轻微拉毛啃伤，顶出阻力偏大；因仓库无备件，当班机修仅做砂纸临时抛光后装模开夜班。"),
        # CASE-02 normal check
        ("MNT-2026-109", "MACHINE", "INJ-04", "N/A", "CHECK", "2026-04-05 07:30:00",
         "INJ-04班前例行点检：料筒温控五段曲线、锁模力、射胶背压全部正常，无异常报警。"),
        # CASE-03 true escape (jig expired BEFORE production)
        ("MNT-2026-112", "JIG", "JIG-LEAK-02", "N/A", "CHECK", "2026-04-07 10:30:00",
         "气密测试治具JIG-LEAK-02硅胶密封圈边缘发硬轻微老化，校准标签已超期7天，因生产催单未停机更换，暂留用。"),
        # CASE-03 TIMELINE TRAP (3 days AFTER WO-260408-D completion!)
        ("MNT-2026-205", "MACHINE", "INJ-05", "N/A", "REPAIR", "2026-04-11 09:30:00",
         "INJ-05主油缸液压油封严重老化漏油导致压力波动，停机大修更换全套密封件（维修发生于4月11日）。"),
        # CASE-04 vague check (missing physical details)
        ("MNT-2026-220", "MACHINE", "INJ-02", "N/A", "CHECK", "2026-04-12 21:00:00",
         "INJ-02夜班例行点检：机械手抓取正常，温控仪表无报警，未记录人工手动参数调整。"),
        # CASE-05 normal check
        ("MNT-2026-235", "MACHINE", "INJ-07", "N/A", "CHECK", "2026-04-16 07:30:00",
         "INJ-07开机点检正常，液压油温及保压切换稳定，无故障。"),
    ]
    for idx in range(1, 16):
        day = 1 + (idx % 22)
        atype = ["MACHINE", "MOLD", "JIG"][idx % 3]
        aid = {"MACHINE": f"INJ-0{1 + (idx % 6)}", "MOLD": f"MOLD-N{100 + idx}", "JIG": f"JIG-CHK-0{1 + (idx % 3)}"}[atype]
        ds03_rows.append((
            f"MNT-2026-{300 + idx:03d}",
            atype,
            aid,
            "ALL" if atype == "MOLD" else "N/A",
            "CALIBRATION" if atype == "JIG" else "CHECK",
            f"2026-03-{day:02d} {8 + (idx % 10):02d}:00:00",
            f"例行保养与防错点检合格，设备精度及传感器信号在规定公差内。",
        ))
    _insert_many(
        conn,
        """INSERT INTO maintenance_logs
        (log_id, asset_type, asset_id, mold_cavity, action_type, event_timestamp, technician_note)
        VALUES (?, ?, ?, ?, ?, ?, ?)""",
        ds03_rows,
    )

    # ------------------------------------------------------------------
    # DS-04: iqc_materials (Case lots + 12 Noise)
    # ------------------------------------------------------------------
    ds04_rows = [
        # CASE-01 normal material
        ("IQC-2026-310", "PA66-260402-A1", "金发科技(一级主供)", "PA66+30%GF", "含水率 0.08%", "<= 0.20%", "PASS",
         "一级主供原厂密封铝箔袋完好，实测含水率0.08%优异，灰分30.1%达标。", "2026-04-03 10:00:00"),
        # CASE-02 borderline moisture PASS
        ("IQC-2026-345", "PA66-260328-B2", "华南新材(二级备选)", "PA66+30%GF", "含水率 0.19%", "<= 0.20%", "PASS",
         "二级备选料，外包装有轻微受潮压痕，实测含水率0.19%压线合格放行。", "2026-03-29 14:20:00"),
        # CASE-03 copper pin micro-burr
        ("IQC-2026-360", "PIN-260406", "精密冲压五金厂", "铜针嵌件 CuSn6", "局部镀层毛刺 0.03mm", "<= 0.05mm", "PASS",
         "高倍放大镜抽检发现嵌件封胶区边缘有轻微冲压拉丝毛刺（0.03mm），未超常规判定上限放行。", "2026-04-06 15:00:00"),
        # CASE-04 normal material
        ("IQC-2026-380", "PA66-260409-A1", "金发科技(一级主供)", "PA66+30%GF", "含水率 0.07%", "<= 0.20%", "PASS",
         "主供原料批次外观颗粒均匀，含水率0.07%，检验正常放行。", "2026-04-09 11:00:00"),
        # CASE-05 B-line borderline moisture PASS
        ("IQC-2026-402", "PA66-260413-B3", "华南新材(二级备选)", "PA66+30%GF", "含水率 0.18%", "<= 0.20%", "PASS",
         "二级备选料新批号，包装密封度一般，实测含水率0.18%接近上限压线放行。", "2026-04-13 10:00:00"),
    ]
    for idx in range(1, 15):
        day = idx
        ds04_rows.append((
            f"IQC-2026-{410 + idx:03d}",
            f"MAT-2603{10 + idx:02d}",
            "金发科技(一级主供)" if idx % 2 == 0 else "东莞精冲电子",
            "PA66+30%GF" if idx % 2 == 0 else "PBT+20%GF",
            f"含水率 0.0{5 + (idx % 4)}%",
            "<= 0.20%",
            "PASS",
            "随货COA齐全，常规抽检全部指标在标准中心值附近，合格入库。",
            f"2026-03-{day:02d} 11:30:00",
        ))
    _insert_many(
        conn,
        """INSERT INTO iqc_materials
        (iqc_id, material_lot_id, supplier_name, material_spec, measured_value, spec_limit, iqc_result, inspector_note, event_timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        ds04_rows,
    )

    # ------------------------------------------------------------------
    # DS-05: historical_8d_archive (verified + 1 unverified draft to verify dirty-memory isolation)
    # ------------------------------------------------------------------
    ds05_rows = [
        ("8D-2025-089", "CONN-HV-802", "CONN-HV-805",
         "高压连接器壳体装配后局部应力发白，注塑工段与B线共用干燥烘料系统",
         "干燥机加热管接触不良导致实际烘料温度低于设定值15度",
         "未设置料斗出口实时温度报警连锁", 1, "2025-11-18 16:00:00"),
        ("8D-2025-102", "SENS-HSG-301", "SENS-HSG-302",
         "传感器外壳边缘飞边超差",
         "分型面排气槽积碳清理不及时且锁模力下限偏低",
         "首件检验未对分型面合模线做倍率镜检查", 1, "2025-12-20 15:30:00"),
        ("8D-2026-004", "SEAL-PIN-509", "SEAL-PIN-510",
         "嵌件注塑表面缩痕外观不良",
         "保压切换位置设定偏后且模具冷却水路局部堵塞",
         "过程巡检未核查模具模温机回水流量计", 1, "2026-01-22 14:10:00"),
        ("8D-2026-011", "REL-COV-210", "",
         "继电器盖板表面轻微流痕",
         "浇口套流道表面粗糙度上升",
         "外观标准样板未覆盖暗光角度检验", 1, "2026-02-15 17:00:00"),
        # Unverified draft: MUST NEVER be returned by search_historical_8d_and_sisters
        ("8D-2026-DRAFT-99", "ECU-BRK-104", "",
         "电控支架发白与熔接痕（未验证AI草稿，仅供测试隔离用）",
         "未经核实猜测保压不足",
         "未经核实猜测巡检遗漏", 0, "2026-04-13 09:00:00"),
    ]
    _insert_many(
        conn,
        """INSERT INTO historical_8d_archive
        (case_id, part_no, shared_process_parts, symptom_summary, occurrence_root_cause, escape_root_cause, verified_by_human, closed_timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        ds05_rows,
    )

    conn.commit()
    return get_table_counts(conn)


def get_table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    """Return row count for each factory data table."""
    tables = [
        "complaints_inspection",
        "production_ecn",
        "maintenance_logs",
        "iqc_materials",
        "historical_8d_archive",
    ]
    counts: dict[str, int] = {}
    for table in tables:
        counts[table] = int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    counts["total_factory_rows"] = sum(counts.values())
    return counts
