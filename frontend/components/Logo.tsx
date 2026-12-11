const FACES = ["rotateY(0deg)", "rotateY(90deg)", "rotateY(180deg)", "rotateY(-90deg)", "rotateX(90deg)", "rotateX(-90deg)"];

export function Logo() {
  return (
    <span className="flex items-center gap-2.5 font-semibold tracking-tight">
      <span aria-hidden className="grid size-7 place-items-center [perspective:90px]">
        <span className="cube">
          {FACES.map((face) => (
            <span key={face} style={{ transform: `${face} translateZ(9px)` }} />
          ))}
        </span>
      </span>
      ChangeGuard
    </span>
  );
}
