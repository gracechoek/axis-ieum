import { StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "./index.css";
import { AsOfContext } from "./lib/api";
import { ToastProvider } from "./components/ui";
import Layout from "./components/Layout";
import Overview from "./pages/Overview";
import Programs from "./pages/Programs";
import ProgramDetail from "./pages/ProgramDetail";
import Review from "./pages/Review";
import Leads from "./pages/Leads";
import Contacts from "./pages/Contacts";
import ContactDetail from "./pages/ContactDetail";
import Content from "./pages/Content";
import Analytics from "./pages/Analytics";
import Graph from "./pages/Graph";
import Policies from "./pages/Policies";
import Onsite from "./pages/Onsite";
import Ticket from "./pages/Ticket";
import CheckIn from "./pages/CheckIn";

const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 15_000, refetchOnWindowFocus: false } } });

// 기준일은 체크인 화면을 새 탭으로 열어도 유지되도록 브라우저에 기억합니다 (데모 편의).
const readAsOf = () => { try { return localStorage.getItem("ieum.asOf") || "2026-09-30"; } catch { return "2026-09-30"; } };

function App() {
  const [asOf, setAsOfState] = useState(readAsOf);
  const setAsOf = (v: string) => { setAsOfState(v); try { localStorage.setItem("ieum.asOf", v); } catch { /* 저장 불가 시 무시 */ } };
  return (
    <AsOfContext.Provider value={{ asOf, setAsOf }}>
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <BrowserRouter>
            <Routes>
              <Route path="ticket/:token" element={<Ticket />} />
              <Route path="checkin/:eventId" element={<CheckIn />} />
              <Route element={<Layout />}>
                <Route index element={<Overview />} />
                <Route path="programs" element={<Programs />} />
                <Route path="programs/:id" element={<ProgramDetail />} />
                <Route path="review" element={<Review />} />
                <Route path="leads" element={<Leads />} />
                <Route path="onsite" element={<Onsite />} />
                <Route path="contacts" element={<Contacts />} />
                <Route path="contacts/:email" element={<ContactDetail />} />
                <Route path="content" element={<Content />} />
                <Route path="analytics" element={<Analytics />} />
                <Route path="graph" element={<Graph />} />
                <Route path="policies" element={<Policies />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </ToastProvider>
      </QueryClientProvider>
    </AsOfContext.Provider>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
