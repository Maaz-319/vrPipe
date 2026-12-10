function required(name: string, value: string | undefined): string {
  if (!value) {
    throw new Error(`${name} is not set. Copy frontend/.env.example to .env.local and fill it in.`);
  }
  return value;
}

export function apiUrl(): string {
  return required("NEXT_PUBLIC_API_URL", process.env.NEXT_PUBLIC_API_URL);
}

export function apiToken(): string {
  return required("NEXT_PUBLIC_API_TOKEN", process.env.NEXT_PUBLIC_API_TOKEN);
}
