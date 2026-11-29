export default function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p className="flash flash-error" role="alert">
      {message}
    </p>
  );
}
