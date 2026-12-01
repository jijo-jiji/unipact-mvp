import React, { useEffect, useRef, useState } from 'react';

// The activity proposal paper as MIIT's "Template Proposal SAF 2026" lays it out, filled from the data the
// backend builds (campus/saf_paper.py), so this preview and the printed PDF always match. Pages are A4 at
// 96 dpi (794 px wide) and zoom down to fit a phone screen.

const PAGE_WIDTH = 794;

const Tick = ({ on }) => (on ? (
  <svg viewBox="0 0 16 16" width="15" height="15" aria-label="Ticked" role="img" className="mx-auto">
    <path d="M2 8.5 6 12.5 14 3.5" fill="none" stroke="#000" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
) : null);

const cell = 'border border-black';
const STATE = {
  signed: { text: 'Signed online', className: 'text-[#0F7B3E]' },
  pending: { text: 'Awaiting signature', className: 'text-[#6B6B6B]' },
  rejected: { text: 'Not supported', className: 'text-[#C00000]' },
  not_required: { text: 'Not required for this proposal', className: 'text-[#6B6B6B]' },
};

const Page = ({ children, running, number }) => (
  <div data-paper-page={number} className="bg-white text-black shadow-[0_2px_14px_rgba(10,23,72,0.18)] mx-auto relative [&_h2]:font-[inherit] [&_h3]:font-[inherit] [&_h2]:text-black [&_h3]:text-black"
    style={{ width: PAGE_WIDTH, minHeight: 1123, padding: '46px 57px 60px', fontFamily: 'Arial, Helvetica, sans-serif' }}>
    {running && <p className="text-right text-[11px] font-bold text-[#C00000] mb-6">{running}</p>}
    {children}
    <p className="absolute left-[57px] right-[57px] bottom-6 flex justify-between text-[9px] text-[#6B6B6B]">
      <span>{number > 1 ? 'Filled and signed on UniPact Campus. Each signature is recorded with the signer’s account, date and time.' : ''}</span>
      <span>Page {number}</span>
    </p>
  </div>
);

const Section = ({ n, title, children }) => (
  <div className="mt-5">
    <h3 className="font-bold text-[14px]">{n}.&nbsp;&nbsp;{title}</h3>
    <div className="pl-7 mt-2 text-[13.5px] leading-[1.75] text-justify whitespace-pre-line">{children}</div>
  </div>
);

const SignatureBox = ({ box }) => {
  const state = STATE[box.state] || STATE.pending;
  const blank = box.state === 'not_required' && !box.name;
  return (
    <div className="text-center text-[12.5px] leading-[1.45] py-6 px-3">
      <p className={`italic text-[11px] mb-2 ${state.className}`}>{state.text}{box.state === 'signed' && box.date ? `, ${box.date}` : ''}</p>
      {!blank && (
        <>
          <p className="font-bold">{box.name || ' '}</p>
          <p>{box.position}</p>
          <p>{box.unit}</p>
          {box.comment && <p className="italic text-[11px] mt-1">“{box.comment}”</p>}
        </>
      )}
    </div>
  );
};

const Decision = ({ d }) => {
  const state = STATE[d.state] || STATE.pending;
  return (
    <table className="w-full border-collapse text-[12.5px] mb-8">
      <tbody>
        <tr><td colSpan={2} className={`${cell} bg-[#EFEFEF] text-center font-bold`}>{d.heading}</td></tr>
        <tr>
          <td className={`${cell} bg-[#EFEFEF] text-center font-bold`}>{d.comment_heading}</td>
          <td className={`${cell} bg-[#EFEFEF] text-center font-bold w-[170px]`}>DECISION</td>
        </tr>
        <tr>
          <td className={`${cell} px-2 py-2 align-middle`}>{['signed', 'rejected'].includes(d.state) ? d.comment : ''}</td>
          <td className={`${cell} px-2 py-2`}>
            {d.options.map((option, i) => (
              <div key={option} className="flex items-center gap-2 my-1">
                <span className="border border-black w-6 h-[18px] flex items-center"><Tick on={d.chosen === i} /></span>
                <span className="font-bold">{option}</span>
              </div>
            ))}
          </td>
        </tr>
        <tr>
          <td colSpan={2} className={`${cell} pt-8 pb-4`} style={{ paddingLeft: 170 }}>
            <p className={`italic text-[11px] ${state.className}`}>{state.text}</p>
            <p className="border-b border-black w-[300px] mt-1 mb-1" />
            <p className="font-bold">{d.name || ' '}</p>
            <p className="font-bold">{d.position}</p>
            <p className="font-bold">{d.unit}</p>
            <p><span className="font-bold">Date:</span> {d.date}</p>
          </td>
        </tr>
      </tbody>
    </table>
  );
};

const SafPaper = ({ paper }) => {
  const wrap = useRef(null);
  const [zoom, setZoom] = useState(1);
  useEffect(() => {
    const el = wrap.current;
    if (!el) return undefined;
    const fit = () => setZoom(Math.min(1, el.clientWidth / PAGE_WIDTH));
    fit();
    const observer = new ResizeObserver(fit);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const m = paper.matrix;
  const finance = paper.decisions.filter((d) => d.heading.startsWith('HEAD OF'));
  const approvalBoxes = paper.decisions.filter((d) => !d.heading.startsWith('HEAD OF'));
  const lines = paper.budget ? Math.max(paper.budget.rows.length, paper.budget.sources.length) : 0;
  const head = 'text-[9.5px] font-bold text-center leading-tight px-1 py-1';

  return (
    <div ref={wrap} className="w-full min-w-0 overflow-hidden" style={{ contain: 'inline-size' }}>
      <div className="space-y-5" style={{ zoom }}>
        <Page number={1}>
          <div className="flex justify-between items-start">
            <div>
              <table className="border-collapse">
                <tbody>
                  <tr>
                    {['SECTOR PROPOSER', 'CATEGORY', 'BUDGET BELOW RM 5K', 'BUDGET ABOVE RM 5K'].map((h) => <td key={h} className={`${cell} ${head} w-[80px]`}>{h}</td>)}
                  </tr>
                  <tr>
                    <td rowSpan={2} className={`${cell} text-center font-bold text-[15px]`}>{m.sector}</td>
                    <td className={`${cell} ${head}`}>WITH SAF</td>
                    <td className={cell}><Tick on={m.with_saf && !m.above_threshold} /></td>
                    <td className={cell}><Tick on={m.with_saf && m.above_threshold} /></td>
                  </tr>
                  <tr>
                    <td className={`${cell} ${head}`}>WITHOUT SAF</td>
                    <td className={cell}><Tick on={!m.with_saf && !m.above_threshold} /></td>
                    <td className={`${cell} bg-[#BDBDBD]`}><Tick on={!m.with_saf && m.above_threshold} /></td>
                  </tr>
                </tbody>
              </table>
              <p className="text-[10px] mt-1">*SAF – Student Activity Fund</p>
            </div>
            <div>
              <table className="border-collapse">
                <tbody>
                  {paper.secretariat.map((s, i) => (
                    <tr key={s.label}>
                      {i === 0 && <td rowSpan={4} className={`${cell} ${head} w-[110px]`}>APPROVAL<br /><span className="font-normal">(To be filled by secretariat)</span></td>}
                      <td className={`${cell} ${head} w-[70px]`}>{s.label}</td>
                      <td className={`${cell} w-[36px] h-[22px]`}><Tick on={s.ticked} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {paper.approval_number && <p className="text-[11px] mt-1">Approval no.: <span className="font-bold">{paper.approval_number}</span></p>}
            </div>
          </div>
          <img src="/campus/unikl-miit-logo.png" alt="UniKL MIIT, Malaysian Institute of Information Technology" className="mx-auto mt-5" width={220} height={84} />
          <h2 className="text-center font-bold underline text-[15px] mt-4">{paper.heading}</h2>
          <table className="w-full mt-5 text-[14px]">
            <tbody>
              {paper.memo.map(([k, v]) => (
                <tr key={k} className="border-b border-dotted border-black">
                  <td className="py-1 w-[100px]">{k}</td><td className="w-[20px]">:</td><td className="font-bold">{v}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="border border-black mt-7 px-7 pb-6 pt-2">
            <Section n={1} title="Introduction">{paper.introduction}</Section>
            <Section n={2} title="Background">{paper.background}</Section>
            <div className="mt-5">
              <h3 className="font-bold text-[14px]">3.&nbsp;&nbsp;Objectives</h3>
              <ol className="pl-7 mt-2 text-[13.5px] leading-[1.75]">
                {paper.objectives.map((o, i) => <li key={i} className="flex gap-4"><span>3.{i + 1}</span><span>{o}</span></li>)}
              </ol>
            </div>
          </div>
          <div className="text-[10px] mt-3 leading-snug">
            <p>Remarks:</p>
            <ol className="list-decimal pl-6">{paper.remarks.map((r) => <li key={r}>{r}</li>)}</ol>
          </div>
        </Page>

        <Page number={2} running={paper.running_title}>
          <div className="border border-black px-7 pb-8 pt-2">
            <div className="mt-5">
              <h3 className="font-bold text-[14px]">4.&nbsp;&nbsp;Program Overview</h3>
              <table className="border-collapse mt-3 ml-7 text-[13.5px]" style={{ width: 'calc(100% - 28px)' }}>
                <tbody>
                  {paper.overview.map(([k, v]) => (
                    <tr key={k}>
                      <td className={`${cell} font-bold text-center py-2 w-[140px]`}>{k}</td>
                      <td className={`${cell} font-bold text-center w-[24px]`}>:</td>
                      <td className={`${cell} px-3`}>{v}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Section n={5} title="Justifications">{paper.justification}</Section>
            <div className="mt-5">
              <h3 className="font-bold text-[14px]">6.&nbsp;&nbsp;Financial Implication (If Any)</h3>
              {paper.budget ? (
                <>
                  <table className="w-full border-collapse mt-3 text-[12px]">
                    <thead>
                      <tr className="bg-[#EFEFEF]">{['No', 'Item', 'Price', 'Quantity', 'Total (RM)', 'Budget from'].map((h) => <th key={h} className={`${cell} px-1`}>{h}</th>)}</tr>
                    </thead>
                    <tbody>
                      {Array.from({ length: lines }).map((_, i) => {
                        const r = paper.budget.rows[i];
                        const s = paper.budget.sources[i];
                        return (
                          <tr key={i}>
                            <td className={`${cell} text-center w-[30px]`}>{r?.no}</td>
                            <td className={`${cell} px-2`}>{r?.item}</td>
                            <td className={`${cell} px-2 text-right`}>{r?.price}</td>
                            <td className={`${cell} text-center`}>{r?.quantity}</td>
                            <td className={`${cell} px-2 text-right`}>{r?.total}</td>
                            <td className={`${cell} text-center text-[#C00000] w-[120px] leading-tight py-1`}>{s && <>{s[0]}<br />{s[1]}</>}</td>
                          </tr>
                        );
                      })}
                      <tr>
                        <td className={cell} />
                        <td colSpan={3} className={`${cell} text-right font-bold px-2`}>Total</td>
                        <td className={`${cell} text-right font-bold px-2`}>{paper.budget.total}</td>
                        <td className={cell} />
                      </tr>
                    </tbody>
                  </table>
                  <table className="w-full border-collapse mt-4 text-[12px]">
                    <tbody>
                      <tr className="bg-[#EFEFEF]">{['Budget Code', 'Allocation', 'Utilised', 'Balance', ''].map((h, i) => <td key={i} className={`${cell} font-bold text-center`}>{h}</td>)}</tr>
                      <tr className="h-[56px]">{[0, 1, 2, 3, 4].map((i) => <td key={i} className={cell} />)}</tr>
                    </tbody>
                  </table>
                  <p className="text-[10px] mt-1">For Management &amp; Finance use.</p>
                </>
              ) : <p className="pl-7 mt-2 text-[13.5px]">No budget is requested for this programme.</p>}
            </div>
            <Section n={7} title="Conclusion">{paper.conclusion}</Section>
          </div>
        </Page>

        <Page number={3} running={paper.running_title}>
          <table className="w-full border-collapse">
            <tbody>
              {paper.signatures.map((pair, row) => (
                <React.Fragment key={row}>
                  <tr>
                    <td rowSpan={2} className={`${cell} text-[11px] leading-snug px-2 w-[92px] align-middle`}>Signature<br />Name:<br />Position:<br /><span className="text-[#C00000]">Date:<br />(Compulsory)</span></td>
                    {pair.map((box) => <td key={box.heading} className={`${cell} bg-[#EFEFEF] text-center font-bold text-[12.5px]`}>{box.heading}</td>)}
                  </tr>
                  <tr>{pair.map((box) => <td key={box.heading} className={`${cell} w-1/2 align-middle`}><SignatureBox box={box} /></td>)}</tr>
                </React.Fragment>
              ))}
            </tbody>
          </table>
          <div className="mt-8">{finance.map((d) => <Decision key={d.heading} d={d} />)}</div>
        </Page>

        {approvalBoxes.length > 0 && (
          <Page number={4} running={paper.running_title}>
            <div className="mt-16">{approvalBoxes.map((d) => <Decision key={d.heading} d={d} />)}</div>
          </Page>
        )}
      </div>
    </div>
  );
};

export default SafPaper;
