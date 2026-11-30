export interface SennaLogoProps {
  size?: number;
  className?: string;
}

/** Senna icon. Uses currentColor, so it works on light and dark backgrounds. */
export function SennaLogo({ size = 24, className }: SennaLogoProps) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 1000 1000"
      fill="currentColor"
      role="img"
      aria-label="Senna"
    >{/* path comes from the brand file Logo/Icon/Light.svg */}
      <path d="M727.993 500C870.087 500 847.484 624.87 786.456 685.938L669.698 796.224C626.706 836.328 553.412 848.785 522.139 850H217L584.077 500H727.993ZM414.923 500H271.007C128.913 500 151.516 375.13 212.544 314.062L329.302 203.776C372.294 163.672 445.588 151.215 476.861 150H782L414.923 500Z" />
    </svg>
  );
}
