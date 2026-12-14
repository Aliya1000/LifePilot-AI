import { Route, Routes } from "react-router-dom";
import AuthPlaceholderPage from "./pages/AuthPlaceholderPage";
import LandingPage from "./pages/LandingPage";
import SetupStatusPage from "./pages/SetupStatusPage";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/auth" element={<AuthPlaceholderPage />} />
      <Route path="/setup-status" element={<SetupStatusPage />} />
    </Routes>
  );
}
