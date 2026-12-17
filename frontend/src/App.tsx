import { lazy, Suspense } from "react";
import { Link, NavLink, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { Button, Spin } from "antd";
import { FolderOpenOutlined, ReadOutlined, BarChartOutlined, LogoutOutlined } from "@ant-design/icons";
import { clearToken, getToken } from "./api/client";
import { Brand } from "./components/Brand";
import Login from "./pages/Login";

const Documents = lazy(() => import("./pages/Documents"));
const Workbench = lazy(() => import("./pages/Workbench"));
const Review = lazy(() => import("./pages/Review"));
const Stats = lazy(() => import("./pages/Stats"));

function Shell() {
  const navigate = useNavigate();
  if (!getToken()) return <Navigate to="/login" replace />;
  const email = localStorage.getItem("learncard_email") || "";
  return <>
    <header className="top"><div className="wrap">
      <Link to="/documents"><Brand /></Link>
      <nav>
        <NavLink to="/documents"><FolderOpenOutlined />资料库</NavLink>
        <NavLink to="/review"><ReadOutlined />今日复习</NavLink>
        <NavLink to="/stats"><BarChartOutlined />学习统计</NavLink>
      </nav>
      <div className="account">
        <span className="avatar" title={email}>{email[0]?.toUpperCase()}</span>
        <span className="email">{email}</span>
        <Button type="text" title="退出登录" aria-label="退出登录" icon={<LogoutOutlined />}
          onClick={() => { clearToken(); localStorage.removeItem("learncard_email"); navigate("/login"); }} />
      </div>
    </div></header>
    <main className="wrap">
      <Suspense fallback={<Spin className="loading" />}>
        <Routes>
          <Route path="/documents" element={<Documents />} />
          <Route path="/documents/:id" element={<Workbench />} />
          <Route path="/review" element={<Review />} />
          <Route path="/stats" element={<Stats />} />
          <Route path="*" element={<Navigate to="/documents" replace />} />
        </Routes>
      </Suspense>
    </main>
  </>;
}

export default function App() {
  return <Routes>
    <Route path="/login" element={<Login />} />
    <Route path="/*" element={<Shell />} />
  </Routes>;
}
