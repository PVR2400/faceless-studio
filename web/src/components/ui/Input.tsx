export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input className="border border-gray-300 rounded-md p-2 w-full" {...props} />;
}

export function Button(props: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button className="bg-blue-600 text-white px-4 py-2 rounded-md" {...props} />
  );
}