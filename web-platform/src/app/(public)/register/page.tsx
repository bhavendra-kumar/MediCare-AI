import { Suspense } from "react";
import { RegisterComponent } from "@/components/signup/Register";

export default function Page() {
  return (
    <Suspense fallback={null}>
      <RegisterComponent />
    </Suspense>
  );
}
