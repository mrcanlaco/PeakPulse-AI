import React from 'react';
import { Flame, ShieldCheck, BarChart3, Lock, Layers } from 'lucide-react';
import { useTranslation } from '../i18n/LanguageContext';

export const PumpMicrocapDocPanel: React.FC = () => {
  const { language } = useTranslation();
  const tr = (vi: string, en: string, zh: string, ko: string) =>
    language === 'en' ? en : language === 'zh' ? zh : language === 'ko' ? ko : vi;

  return (
    <div className="flex-1 min-h-0 overflow-y-auto pr-1 pb-16 space-y-4 text-xs text-slate-300">
      {/* Header */}
      <div className="rounded-xl border border-orange-500/30 bg-slate-900/80 p-4">
        <div className="flex flex-wrap items-center gap-2 mb-2">
          <span className="inline-flex items-center gap-1 rounded-full border border-orange-500/40 bg-orange-500/15 px-2.5 py-0.5 text-[10px] font-bold text-orange-300">
            <Flame className="w-3 h-3" />
            {tr('Nhánh B · Độc lập với Fibo Short', 'Track B · Independent from Fibo Short', '分支 B · 独立于 Fibo Short', '트랙 B · Fibo Short와 완전 독립')}
          </span>
          <span className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-950 px-2.5 py-0.5 text-[10px] font-mono text-slate-300">
            <Lock className="w-3 h-3 text-amber-400" />
            {tr('Trạng thái: Pha 2 Shadow Paper (orders_allowed: false)', 'Status: Phase 2 Shadow Paper (orders_allowed: false)', '状态：第二阶段影子纸盘 (orders_allowed: false)', '상태: 2단계 섀도우 페이퍼 (orders_allowed: false)')}
          </span>
        </div>
        <h2 className="text-base font-bold text-slate-100">
          {tr(
            'Phương Pháp Săn Bơm Xả Coin Vốn Hóa Nhỏ ($10M–$500M)',
            'Micro-Cap Pump-Dump Reversal Methodology ($10M–$500M)',
            '小市值币拉砸反转策略方法论 ($10M–$500M)',
            '중소형주 펌프덤프 반전 전략 방법론 ($10M–$500M)'
          )}
        </h2>
        <p className="text-slate-400 mt-1 leading-relaxed">
          {tr(
            'Nhánh B chuyên săn các mã vốn hóa lưu hành $10M–$500M bị đẩy giá nóng (+12%/24h trở lên) rồi xuất hiện dấu hiệu xả hàng sau đỉnh — tách biệt hoàn toàn với Nhánh A (Fibo Short trên rổ PIT Top-50) về vũ trụ coin, quy tắc vào/thoát lệnh, cơ sở dữ liệu SQLite và sổ theo dõi.',
            'Track B targets $10M–$500M circulating market-cap coins experiencing parabolic pumps (≥ +12%/24h) followed by post-peak distribution — fully isolated from Track A (Fibo Short on PIT Top-50) in universe, rules, SQLite storage, and shadow accounting.',
            '分支 B 专注于流通市值 $10M–$500M、出现急拉（≥ +12%/24h）并在见顶后显露派发衰竭信号的币种——在币池、进出场规则、SQLite 数据库与账本上与分支 A（Top-50 Fibo Short）彻底隔离。',
            '트랙 B는 유통 시가총액 $10M–$500M 구간에서 급등(24h ≥ +12%) 후 고점 분산 약세를 보이는 코인을 추적하며, 유니버스·규칙·SQLite 저장소·섀도우 원장 모두 트랙 A(Fibo Short Top-50)와 완전히 분리됩니다.'
          )}
        </p>
      </div>

      {/* 3-Month VPS Historical Audit Summary */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-3">
        <div className="flex items-center gap-2 text-amber-300 font-bold uppercase tracking-wider text-xs">
          <BarChart3 className="w-4 h-4" />
          {tr(
            '1. Bằng Chứng Kiểm Định 3 Tháng Dữ Liệu Thực VPS (2026-09 → 2026-11)',
            '1. 3-Month VPS Historical Audit Evidence (2026-09 → 2026-11)',
            '1. VPS 3个月真实历史数据回测证据 (2026-09 → 2026-11)',
            '1. VPS 3개월 실측 히스토리 감사 결과 (2026-09 → 2026-11)'
          )}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 font-mono">
          <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-3">
            <div className="text-[10px] text-slate-500">{tr('Quy mô mẫu sạch', 'Clean Sample Scope', '样本规模', '샘플 규모')}</div>
            <div className="text-sm font-bold text-slate-100 mt-1">1,025 {tr('sự kiện độc lập', 'independent episodes', '独立事件', '독립 이벤트')}</div>
            <div className="text-[11px] text-slate-400 mt-0.5">105,061 {tr('bản ghi · 236 coin', 'rows · 236 coins', '条记录 · 236币种', '레코드 · 236코인')}</div>
          </div>
          <div className="rounded-lg border border-rose-900/50 bg-rose-950/15 p-3">
            <div className="text-[10px] text-rose-300">{tr('Vào sớm ngây thơ (Không lọc)', 'Naive Early Top-Picking', '无过滤盲目摸顶', '무필터 조기 고점 숏')}</div>
            <div className="text-sm font-bold text-rose-300 mt-1">EV -2.76% · p90 MAE 39.7%</div>
            <div className="text-[11px] text-slate-400 mt-0.5">{tr('Âm cả 3/3 tháng · 23.5% bị kéo ≥ +30%', 'Negative 3/3 months · 23.5% squeezed ≥ +30%', '3个月全负 · 23.5% 遭遇 ≥ +30% 轧空', '3개월 모두 음수 · 23.5%가 ≥ +30% 스퀴즈')}</div>
          </div>
          <div className="rounded-lg border border-emerald-900/50 bg-emerald-950/15 p-3">
            <div className="text-[10px] text-emerald-300">{tr('Lọc Taker Sell ≥ 52%', 'Taker Sell ≥ 52% Filter', 'Taker Sell ≥ 52% 过滤', 'Taker Sell ≥ 52% 필터')}</div>
            <div className="text-sm font-bold text-emerald-300 mt-1">p90 MAE 28.7% · Squeeze 9.8%</div>
            <div className="text-[11px] text-slate-400 mt-0.5">{tr('Giảm một nửa rủi ro kéo giật ≥ +30%', 'Halves ≥ +30% squeeze rate (23.5% → 9.8%)', '将 ≥ +30% 轧空概率砍半 (23.5% → 9.8%)', '≥ +30% 스퀴즈 확률 절반 축소 (23.5% → 9.8%)')}</div>
          </div>
        </div>
      </div>

      {/* Survival Rules + Architecture Comparison */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-emerald-300 font-bold uppercase tracking-wider text-xs">
            <ShieldCheck className="w-4 h-4" />
            {tr('2. Bộ Quy Tắc Sinh Tồn Shadow Paper (Pha 2)', '2. Phase 2 Shadow Paper Survival Rules', '2. 第二阶段影子纸盘生存规则', '2. 2단계 섀도우 페이퍼 생존 규칙')}
          </div>
          <ul className="space-y-1.5 text-slate-300 list-disc pl-4 leading-relaxed">
            <li><strong>{tr('Vốn hóa xác thực giá:', 'Price-verified Market Cap:', '价格校验市值:', '가격 검증 시가총액:')}</strong> `$10M–$500M` ({tr('đối chiếu giá hợp đồng Binance, loại bỏ lỗi trùng mã coin', 'cross-checked against Binance futures price to block ticker impersonators', '与币安合约价核验，杜绝同名币映射错误', '바이낸스 선물가 대조로 동명 티커 오류 차단')}).</li>
            <li><strong>{tr('Điều kiện vào lệnh:', 'Entry Gates:', '入场门禁:', '진입 조건:')}</strong> `WEAKNESS_OBSERVED` (nến 1H đỏ sau đỉnh) + `Taker Sell ≥ 52%` + `Funding ≥ -5 bps` + `Spread ≤ 35 bps`.</li>
            <li><strong>{tr('Quản trị vốn & Thoát lệnh:', 'Sizing & Exits:', '仓位与风控:', '비중 & 청산:')}</strong> `5% NAV`/lệnh · tối đa `4` vị thế · `SL cứng +16%` · Maker Limit `TP1 -10%` (chốt 50% + kéo SL hòa vốn) · `TP2 -20%` (chốt 50%) · hạn `48h` · cooldown `24h`.</li>
            <li><strong>{tr('Chi phí thực tế:', 'Realistic Costs:', '真实成本:', '실제 비용:')}</strong> Chạy song song 2 tài khoản `VIP6 (2.5+15bps)` & `Stress (5+50bps)` + cộng/trừ funding 8h thực từ Binance `/fapi/v1/fundingRate`.</li>
          </ul>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-cyan-300 font-bold uppercase tracking-wider text-xs">
            <Layers className="w-4 h-4" />
            {tr('3. So Sánh Nhanh: Nhánh A vs Nhánh B', '3. Quick Comparison: Track A vs Track B', '3. 快速对比：分支 A vs 分支 B', '3. 빠른 비교: 트랙 A vs 트랙 B')}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-[11px] text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-slate-500">
                  <th className="py-1.5 pr-2">{tr('Tiêu chí', 'Dimension', '维度', '항목')}</th>
                  <th className="py-1.5 px-2 text-amber-300">{tr('Nhánh A · Fibo Short', 'Track A · Fibo Short', '分支 A · Fibo Short', '트랙 A · Fibo Short')}</th>
                  <th className="py-1.5 pl-2 text-orange-300">{tr('Nhánh B · Pump-Dump', 'Track B · Pump-Dump', '分支 B · Pump-Dump', '트랙 B · Pump-Dump')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                <tr>
                  <td className="py-1.5 pr-2 text-slate-400">{tr('Vũ trụ', 'Universe', '币池', '유니버스')}</td>
                  <td className="py-1.5 px-2">PIT Top-50 (Wick ≤ 3.2%)</td>
                  <td className="py-1.5 pl-2">$10M–$500M ({tr('tăng nóng ≥12%', 'gainers ≥12%', '急拉 ≥12%', '급등 ≥12%')})</td>
                </tr>
                <tr>
                  <td className="py-1.5 pr-2 text-slate-400">{tr('Logic cốt lõi', 'Core Logic', '核心逻辑', '핵심 로직')}</td>
                  <td className="py-1.5 px-2">H4/D1 → H1 · 4 nhân tố + G2</td>
                  <td className="py-1.5 pl-2">1H suy yếu + Taker Sell ≥ 52%</td>
                </tr>
                <tr>
                  <td className="py-1.5 pr-2 text-slate-400">{tr('Sổ Shadow', 'Shadow Ledger', '影子账本', '섀도우 원장')}</td>
                  <td className="py-1.5 px-2">12 TK OOS + 2 Challenger</td>
                  <td className="py-1.5 pl-2">2 TK (`VIP6` + `Stress`)</td>
                </tr>
                <tr>
                  <td className="py-1.5 pr-2 text-slate-400">{tr('Thực thi', 'Execution', '执行状态', '실행 상태')}</td>
                  <td className="py-1.5 px-2 text-emerald-300">Paper $10k (v4.0.27)</td>
                  <td className="py-1.5 pl-2 text-slate-400">{tr('Chưa nối (Chờ đủ mẫu OOS)', 'Locked (OOS collecting)', '未接入（等待 OOS 样本）', '미연동 (OOS 수집 중)')}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};
