import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { ConfigProvider } from "antd";
import zhCN from "antd/locale/zh_CN";
import App from "./App";
import "./index.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ConfigProvider locale={zhCN} theme={{ token: {
      colorPrimary: "#146c55", colorLink: "#146c55", colorText: "#193c33", colorTextSecondary: "#60756e",
      colorBorder: "#d9e3de", borderRadius: 9, controlHeight: 38,
      fontFamily: '"Segoe UI", "Microsoft YaHei", system-ui, sans-serif',
    }, components: { Button: { primaryShadow: "none", defaultShadow: "none" } } }}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </ConfigProvider>
  </React.StrictMode>,
);
