// A banner button. variant="solid" = filled teal (the main action).
export default function Button({ variant, className = "", ...props }) {
  return <button className={`btn ${variant === "solid" ? "solid" : ""} ${className}`.trim()} {...props} />;
}
