import { useEffect } from "react";

import { useAppStore } from "./store";
import { HomeScreen } from "./components/HomeScreen";
import { ProcessingScreen } from "./components/ProcessingScreen";
import { ViewerScreen } from "./components/ViewerScreen";

export default function App() {
  const screen = useAppStore((state) => state.screen);

  // The store pushes one in-app history entry when it leaves the home screen.
  // Android's back gesture pops it; reset without touching history again.
  useEffect(() => {
    const onPopState = () => {
      if (useAppStore.getState().screen !== "home") {
        useAppStore.getState().resetHome();
      }
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  if (screen === "processing") return <ProcessingScreen />;
  if (screen === "viewer") return <ViewerScreen />;
  return <HomeScreen />;
}
