import { lazy, Suspense } from "react";
import { Route, Routes, useLocation } from "react-router";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Shell } from "./components/Shell";
import { LoadingBlock } from "./components/ui";

const Home = lazy(() => import("./workspaces/home/Home"));
const Fleet = lazy(() => import("./workspaces/fleet/Fleet"));
const Device = lazy(() => import("./workspaces/fleet/Device"));
const Market = lazy(() => import("./workspaces/market/Market"));
const Advisor = lazy(() => import("./workspaces/advisor/Advisor"));
const Review = lazy(() => import("./workspaces/review/Review"));
const NotFound = lazy(() => import("./workspaces/home/NotFound"));

export default function App() {
  const location = useLocation();
  const reduce = useReducedMotion();
  const key = location.pathname.split("/")[1] || "home";
  return (
    <Shell>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div key={key}
          initial={reduce ? { opacity: 0 } : { opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          exit={reduce ? { opacity: 0 } : { opacity: 0, y: -6 }}
          transition={{ duration: 0.22, ease: "easeOut" }}>
          <Suspense fallback={<LoadingBlock label="Opening workspace" />}>
            <Routes location={location}>
              <Route path="/" element={<Home />} />
              <Route path="/fleet" element={<Fleet />} />
              <Route path="/fleet/:deviceId" element={<Device />} />
              <Route path="/market" element={<Market />} />
              <Route path="/advisor" element={<Advisor />} />
              <Route path="/review" element={<Review />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </Suspense>
        </motion.div>
      </AnimatePresence>
    </Shell>
  );
}
