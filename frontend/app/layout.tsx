import type { Metadata, Viewport } from "next";
import "./style.css";

export const metadata: Metadata = {
  title: "龙虾脑 · 控制我的 Mac",
  description: "手机确认，在 Mac 上播放电影、加入或创建腾讯会议。",
  robots: { index: false, follow: false },
};
export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#f7f7f3" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
