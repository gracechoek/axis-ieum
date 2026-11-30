import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Loader2 } from "lucide-react";

interface Reg { name: string; company: string; code: string; qr_svg: string; event: { id: string; name: string; date: string } }

/** 입장 QR. 기존 신청 시스템이 참가 확정 메일에 이 페이지(또는 QR 이미지)를 넣습니다. */
export default function Ticket() {
  const { token = "" } = useParams();
  const [reg, setReg] = useState<Reg | null>(null);
  useEffect(() => { fetch(`/api/registrations/${token}`).then((r) => r.json()).then(setReg); }, [token]);

  return (
    <div className="min-h-screen bg-canvas">
      <header className="h-14 border-b border-line bg-white/70 backdrop-blur flex items-center px-6">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-brand flex items-center justify-center">
            <svg width="15" height="15" viewBox="0 0 32 32"><path d="M8 16h15M17 9l7 7-7 7" stroke="white" strokeWidth="3.2" fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>
          </div>
          <span className="font-semibold text-[14px]">이음러닝</span>
        </div>
      </header>
      <main className="max-w-[520px] mx-auto px-6 py-10">
        {!reg ? <div className="flex justify-center py-20 text-ink-3"><Loader2 className="animate-spin" size={18} /></div> : (
          <div className="card p-8 text-center">
            <div className="eyebrow mb-2">입장권</div>
            <h1 className="text-[22px] font-semibold tracking-[-0.02em]">{reg.event.name}</h1>
            <p className="text-sm text-ink-2 mt-1 num">{reg.event.date.replace(/-/g, ".")} · {reg.name} · {reg.company}</p>
            <div className="mx-auto mt-7 w-fit rounded-2xl border border-line p-4 bg-white" dangerouslySetInnerHTML={{ __html: reg.qr_svg }} />
            <div className="mt-4 text-xs text-ink-3">입장 코드</div>
            <div className="num text-[26px] font-semibold tracking-[0.25em] mt-0.5">{reg.code}</div>
            <p className="text-sm text-ink-2 mt-6 leading-6">행사 당일 입구에서 이 QR 코드를 보여 주세요.<br />QR이 읽히지 않으면 입장 코드를 말씀해 주시면 됩니다.</p>
          </div>
        )}
      </main>
    </div>
  );
}
