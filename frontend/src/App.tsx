import { Navigate, Route, Routes } from "react-router-dom";

import Layout from "./components/Layout";
import { GuestOnly, RequireAuth } from "./components/RouteGuards";
import Account from "./pages/Account";
import Home from "./pages/Home";
import Login from "./pages/Login";
import NotFound from "./pages/NotFound";
import { PreviewCreateGroup, PreviewDashboard, PreviewGroups, PreviewHouseholds, PreviewJoin } from "./pages/Previews";
import Privacy from "./pages/Privacy";
import Signup from "./pages/Signup";

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/login" element={<GuestOnly><Login /></GuestOnly>} />
        <Route path="/signup" element={<GuestOnly><Signup /></GuestOnly>} />
        <Route path="/account" element={<RequireAuth><Account /></RequireAuth>} />

        {/* Design previews: not connected to data yet. */}
        <Route path="/preview/join" element={<PreviewJoin />} />
        <Route path="/preview/groups" element={<PreviewGroups />} />
        <Route path="/preview/groups/create" element={<PreviewCreateGroup />} />
        <Route path="/preview/households" element={<PreviewHouseholds />} />
        <Route path="/preview/dashboard" element={<PreviewDashboard />} />
        <Route path="/preview/login" element={<Navigate to="/login" replace />} />
        <Route path="/preview/signup" element={<Navigate to="/signup" replace />} />

        <Route path="*" element={<NotFound />} />
      </Routes>
    </Layout>
  );
}
