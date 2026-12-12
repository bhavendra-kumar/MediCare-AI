import { NextResponse } from "next/server";

const BACKEND_URL =
  process.env.BACKEND_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_API_URL ||
  "http://localhost:8000";

export async function POST(request: Request) {
  try {
    const body = await request.json();
    const { email, purpose } = body;

    if (!email) {
      return NextResponse.json({ error: "Email is required" }, { status: 400 });
    }

    const response = await fetch(`${BACKEND_URL}/auth/otp/send`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, purpose: purpose || "reset_password" }),
    });

    const data = await response.json();
    if (!response.ok || data.success === false) {
      return NextResponse.json(
        { error: data.detail || data.message || "Failed to send verification code" },
        { status: response.ok ? 400 : response.status }
      );
    }

    return NextResponse.json(data);
  } catch (error) {
    const errorMessage = error instanceof Error ? error.message : "Internal server error";
    console.error("Send OTP proxy error:", error);
    return NextResponse.json({ error: errorMessage }, { status: 500 });
  }
}
