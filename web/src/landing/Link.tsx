import { navigate } from "../app/routing";

export function go(e: React.MouseEvent<HTMLAnchorElement>, href: string) {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
  e.preventDefault();
  navigate(href);
}

export function Link({
  href,
  className,
  testId,
  children,
}: {
  href: string;
  className?: string;
  testId?: string;
  children: React.ReactNode;
}) {
  return (
    <a href={href} className={className} data-testid={testId} onClick={(e) => go(e, href)}>
      {children}
    </a>
  );
}
