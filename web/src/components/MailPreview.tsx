import type { ReactNode } from "react";

const URL_RE = /^https?:\/\/\S+$/;

/** 메일 본문을 받는 사람이 보는 모양으로 그리고, 사람마다 달라지는 부분에 표시를 붙입니다. */
export default function MailPreview({ subject, body, to, date, name, title, annotate = true }: {
  subject: string; body: string; to: string; date: string; name?: string; title?: string; annotate?: boolean;
}) {
  const blocks: ReactNode[] = [];
  body.split("\n\n").forEach((para, i) => {
    const lines = para.split("\n");
    const article = (t: string, u: string, lead?: string) => (
      <div key={i} className="mb-3.5">
        {lead && <p className="mb-2">{lead}</p>}
        <div className="relative rounded-lg border border-line bg-[#FBFBFA] px-4 py-3">
          {annotate && <Tag>글 추천</Tag>}
          <div className="font-semibold text-[13.5px]">{t.replace(/^· /, "")}</div>
          <div className="text-2xs text-info mt-0.5 break-all">{u.trim()}</div>
        </div>
      </div>
    );
    if (lines[0].startsWith("· ") && lines[1] && URL_RE.test(lines[1].trim())) { blocks.push(article(lines[0], lines[1])); return; }
    if (lines.length === 3 && lines[1].startsWith("· ") && URL_RE.test(lines[2].trim())) { blocks.push(article(lines[1], lines[2], lines[0])); return; }
    if (para.startsWith("행사 전에 남겨 주신")) {
      blocks.push(
        <div key={i} className="relative mb-3.5 rounded-lg bg-brand-50 border-l-[3px] border-brand px-4 py-3">
          {annotate && <Tag>{para.includes("담당자가 내용을 확인한 뒤") ? "영업 답변 예정" : "질문 답변"}</Tag>}
          <p className="m-0">{para}</p>
        </div>);
      return;
    }
    const nodes: ReactNode[] = [];
    let rest = para;
    const salute = name && title ? `${name} ${title}님` : null;
    if (annotate && salute && rest.startsWith(salute)) {
      nodes.push(<mark key="n" className="bg-[#EEF2FB] text-ink rounded px-0.5">{salute}</mark>);
      rest = rest.slice(salute.length);
    }
    const repeat = annotate ? rest.match(/지난 [^.]+?에 이어 다시 찾아 주셔서 더욱 감사합니다\./) : null;
    if (repeat) {
      const [a, b] = rest.split(repeat[0]);
      nodes.push(a, <mark key="r" className="bg-[#FDF3DC] text-ink rounded px-0.5">{repeat[0]}</mark>, b);
    } else if (annotate && rest.includes("survey.ieumlearning")) {
      const [before, url, after] = rest.split(/(https:\/\/survey\.\S+)/);
      nodes.push(before, <mark key="s" className="bg-[#F1ECFB] text-ink rounded px-0.5 break-all">{url}</mark>, after);
    } else {
      nodes.push(rest);
    }
    blocks.push(<p key={i} className="whitespace-pre-line">{nodes}</p>);
  });

  return (
    <div className="rounded-xl border border-line bg-white overflow-hidden">
      <div className="px-6 py-4 border-b border-line bg-[#FCFCFB]">
        <div className="text-[15px] font-semibold tracking-[-0.01em]">{subject}</div>
        <div className="mt-1.5 grid grid-cols-[68px_1fr] gap-y-0.5 text-xs">
          <span className="text-ink-3">받는 사람</span><span className="text-ink-2 truncate">{to}</span>
          <span className="text-ink-3">보내는 사람</span><span className="text-ink-2">이음러닝 마케팅본부 한서윤</span>
          <span className="text-ink-3">발송 예정</span><span className="text-ink-2 num">{date}</span>
        </div>
      </div>
      <div className="mail-body px-6 py-5 text-[13.5px] leading-[1.8]">{blocks}</div>
    </div>
  );
}

function Tag({ children }: { children: ReactNode }) {
  return <span className="absolute -top-2 right-3 text-[10px] font-semibold tracking-wide px-1.5 h-4 leading-4 rounded bg-night text-white">{children}</span>;
}
