/** PEGTech frontend — routing with Layout wrapper. */
import { BrowserRouter as Router, Routes, Route } from "react-router-dom";
import { Layout } from "./components/Layout";
import { Home } from "./pages/Home";
import { Services } from "./pages/Services";
import { Work } from "./pages/Work";
import { About } from "./pages/About";
import { Contact } from "./pages/Contact";
import { FAQ } from "./pages/FAQ";
import { Privacy } from "./pages/Privacy";
import { Terms } from "./pages/Terms";
import { DataDeletion } from "./pages/DataDeletion";
import { Blog } from "./pages/Blog";
import { Book } from "./pages/Book";
import { Audit } from "./pages/Audit";
import { Careers } from "./pages/Careers";
import { SignIn } from "./pages/SignIn";
import { ClientAccessNotice } from "./pages/ClientAccessNotice";
import { AdminPortal } from "./pages/AdminPortal";
import { ClientsAdmin } from "./pages/admin/ClientsAdmin";
import { ProjectsAdmin } from "./pages/admin/ProjectsAdmin";
import { LeadsAdmin } from "./pages/admin/LeadsAdmin";
import { AuditReportsAdmin } from "./pages/admin/AuditReportsAdmin";
import { IntakeAdmin } from "./pages/admin/IntakeAdmin";
import { EscalationsAdmin } from "./pages/admin/EscalationsAdmin";
import { ProspectingAdmin } from "./pages/admin/ProspectingAdmin";
import { NotFound } from "./pages/NotFound";
import { ThemeProvider } from "./lib/ThemeContext";

function App() {
  return (
    <Router>
      <ThemeProvider>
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
      </ThemeProvider>
    </Router>
  );
}

export default App;
