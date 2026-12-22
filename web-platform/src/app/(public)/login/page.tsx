import { Suspense } from "react";
import { LoginComponent } from "@/components/login/Login";

export default function Page() {
  return (
    <Suspense fallback={null}>
      <LoginComponent />
    </Suspense>
  );
}
