import { lazy, Suspense, useState, useEffect } from "react";
import { Link, NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Button, Spin } from "antd";
import { FolderOpenOutlined, ReadOutlined, BarChartOutlined, LogoutOutlined } from "@ant-design/icons";
import { clearToken, getToken, openAccount, TOKEN_KEY, type Account } from "./api/client";
import { Brand } from "./components/Brand";
import Login from "./pages/Login";

const Documents = lazy(() => import("./pages/Documents"));
const Workbench = lazy(() => import("./pages/Workbench"));
const Review = lazy(() => import("./pages/Review"));
const Stats = lazy(() => import("./pages/Stats"));

function Shell({account, onAccount}: {account: Account; onAccount: (account: Account) => void}) {
  const email = account.email;
  return <>
    <header className="top"><div className="wrap">
      <Link to="/documents"><Brand /></Link>
      <nav>
        <NavLink to="/documents"><FolderOpenOutlined />资料库</NavLink>
        <NavLink to="/review"><ReadOutlined />今日复习</NavLink>
        <NavLink to="/stats"><BarChartOutlined />学习统计</NavLink>
      </nav>
      <div className="account">
        {account.is_guest ? <>
          <Link to="/login">登录</Link>
          <Link className="save-account" to="/login?register=1">注册保存</Link>
        </> : <>
        <span className="avatar" title={email}>{email[0]?.toUpperCase()}</span>
        <span className="email">{email}</span>
        <Button type="text" title="退出登录" aria-label="退出登录" icon={<LogoutOutlined />}
          onClick={() => { clearToken(); location.replace("/"); }} />
        </>}
      </div>
    </div></header>
    <main className="wrap">
      <Suspense fallback={<Spin className="loading" />}>
        <Routes>
          <Route path="/documents" element={<Documents account={account} onAccount={onAccount} />} />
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
  const { pathname } = useLocation();
  const [account, setAccount] = useState<Account>();
  const [failed, setFailed] = useState(false);
  const login = pathname === "/login";

  useEffect(() => {
    const sync = (event: StorageEvent) => {
      if (event.key === TOKEN_KEY && event.newValue !== event.oldValue) location.reload();
    };
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);

  useEffect(() => {
    if (account || (login && !getToken())) return;
    let current = true;
    openAccount().then(data => { if (current) setAccount(data); })
      .catch(() => { if (current) setFailed(true); });
    return () => { current = false; };
  }, [login, account]);

  if (login && (!getToken() || account)) {
    return account && !account.is_guest ? <Navigate to="/documents" replace /> :
      <Login guest={!!account?.is_guest} />;
  }
  if (failed) return <main className="session-error">
    <Brand /><h2>暂时无法打开资料库</h2>
    <p>请检查网络连接，稍后重试。</p>
    <Button type="primary" onClick={() => location.reload()}>重新加载</Button>
  </main>;
  if (!account) return <Spin className="loading" tip="正在打开资料库" fullscreen />;
  return <Shell account={account} onAccount={setAccount} />;
}
