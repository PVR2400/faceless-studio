import { NextRequest, NextResponse } from "next/server";

export async function POST(req: NextRequest) {
  try {
    const body = await req.json();
    const { email, password } = body;

    // For milestone 1, accept any credentials and return a mock token
    // In real implementation, this would validate against backend
    if (email && password) {
      return NextResponse.json({
        token: "mock-jwt-token",
        user: { email, name: "Admin" },
      });
    }

    return NextResponse.json({ error: "Invalid credentials" }, { status: 401 });
  } catch {
    return NextResponse.json({ error: "Invalid request" }, { status: 400 });
  }
}