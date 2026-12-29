/** PEGTech frontend — route-level code splitting with Layout wrapper. */
import { lazy, Suspense } from "react";
import { BrowserRouter as Router, Routes, Route } from "react-router-dom";
import { Layout } from "./components/Layout";
import { NotFound } from "./pages/NotFound";
import { ThemeProvider } from "./lib/ThemeContext";

const Home = lazy(() => import("./pages/Home").then(({ Home }) => ({ default: Home })));
const Services = lazy(() => import("./pages/Services").then(({ Services }) => ({ default: Services })));
const Work = lazy(() => import("./pages/Work").then(({ Work }) => ({ default: Work })));
const About = lazy(() => import("./pages/About").then(({ About }) => ({ default: About })));
const Contact = lazy(() => import("./pages/Contact").then(({ Contact }) => ({ default: Contact })));
const FAQ = lazy(() => import("./pages/FAQ").then(({ FAQ }) => ({ default: FAQ })));
const Privacy = lazy(() => import("./pages/Privacy").then(({ Privacy }) => ({ default: Privacy })));
const Terms = lazy(() => import("./pages/Terms").then(({ Terms }) => ({ default: Terms })));
const DataDeletion = lazy(() => import("./pages/DataDeletion").then(({ DataDeletion }) => ({ default: DataDeletion })));
const Unsubscribe = lazy(() => import("./pages/Unsubscribe").then(({ Unsubscribe }) => ({ default: Unsubscribe })));
const Blog = lazy(() => import("./pages/Blog").then(({ Blog }) => ({ default: Blog })));
const Book = lazy(() => import("./pages/Book").then(({ Book }) => ({ default: Book })));
const Audit = lazy(() => import("./pages/Audit").then(({ Audit }) => ({ default: Audit })));
const Careers = lazy(() => import("./pages/Careers").then(({ Careers }) => ({ default: Careers })));
const SignIn = lazy(() => import("./pages/SignIn").then(({ SignIn }) => ({ default: SignIn })));
const ClientAccessNotice = lazy(() => import("./pages/ClientAccessNotice").then(({ ClientAccessNotice }) => ({ default: ClientAccessNotice })));
const AdminPortal = lazy(() => import("./pages/AdminPortal").then(({ AdminPortal }) => ({ default: AdminPortal })));
const ClientsAdmin = lazy(() => import("./pages/admin/ClientsAdmin").then(({ ClientsAdmin }) => ({ default: ClientsAdmin })));
const ProjectsAdmin = lazy(() => import("./pages/admin/ProjectsAdmin").then(({ ProjectsAdmin }) => ({ default: ProjectsAdmin })));
const LeadsAdmin = lazy(() => import("./pages/admin/LeadsAdmin").then(({ LeadsAdmin }) => ({ default: LeadsAdmin })));
const AuditReportsAdmin = lazy(() => import("./pages/admin/AuditReportsAdmin").then(({ AuditReportsAdmin }) => ({ default: AuditReportsAdmin })));
const IntakeAdmin = lazy(() => import("./pages/admin/IntakeAdmin").then(({ IntakeAdmin }) => ({ default: IntakeAdmin })));
const EscalationsAdmin = lazy(() => import("./pages/admin/EscalationsAdmin").then(({ EscalationsAdmin }) => ({ default: EscalationsAdmin })));
const ProspectingAdmin = lazy(() => import("./pages/admin/ProspectingAdmin").then(({ ProspectingAdmin }) => ({ default: ProspectingAdmin })));

function App() {
  return (
    <Router>
      <ThemeProvider>
        <Suspense fallback={<div className="flex min-h-[60vh] items-center justify-center text-sm text-slate-400">Loading page…</div>}>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/" element={<Home />} />
              <Route path="/services" element={<Services />} />
              <Route path="/work" element={<Work />} />
              <Route path="/about" element={<About />} />
              <Route path="/contact" element={<Contact />} />
              <Route path="/faq" element={<FAQ />} />
              <Route path="/privacy" element={<Privacy />} />
              <Route path="/terms" element={<Terms />} />
              <Route path="/data-deletion" element={<DataDeletion />} />
              <Route path="/unsubscribe" element={<Unsubscribe />} />
              <Route path="/blog" element={<Blog />} />
              <Route path="/book" element={<Book />} />
              <Route path="/audit" element={<Audit />} />
              <Route path="/careers" element={<Careers />} />
              <Route path="/signin" element={<SignIn />} />
              <Route path="/client" element={<ClientAccessNotice />} />
              <Route path="/admin" element={<AdminPortal />} />
              <Route path="/admin/clients" element={<ClientsAdmin />} />
              <Route path="/admin/projects" element={<ProjectsAdmin />} />
              <Route path="/admin/leads" element={<LeadsAdmin />} />
              <Route path="/admin/audits" element={<AuditReportsAdmin />} />
              <Route path="/admin/intake" element={<IntakeAdmin />} />
              <Route path="/admin/escalations" element={<EscalationsAdmin />} />
              <Route path="/admin/prospecting" element={<ProspectingAdmin />} />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
        </Suspense>
      </ThemeProvider>
    </Router>
  );
}

export default App;
