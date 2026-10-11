import { X } from 'lucide-react';
import { Button } from './ui/button';
import {
  Sheet as SheetRoot,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetClose,
} from './ui/sheet';
import type { ReactNode, RefObject } from 'react';

// Shared Delta composition over the generated shadcn Sheet, preserving catalogue focus.
export function Sheet({
  open,
  onClose,
  title,
  description,
  children,
  focusRef,
  wide = false,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description: string;
  children: ReactNode;
  focusRef?: RefObject<HTMLElement | null>;
  wide?: boolean;
}) {
  return (
    <SheetRoot
      open={open}
      onOpenChange={(value) => {
        if (!value) onClose();
      }}
    >
      <SheetContent
        className={'sheet-content ' + (wide ? 'sheet-wide' : '')}
        showCloseButton={false}
        onCloseAutoFocus={(e) => {
          if (focusRef?.current) {
            e.preventDefault();
            focusRef.current.focus();
          }
        }}
      >
        <SheetHeader className="sheet-heading">
          <div>
            <SheetTitle>{title}</SheetTitle>
            <SheetDescription>{description}</SheetDescription>
          </div>
          <SheetClose asChild>
            <Button size="icon" variant="ghost" aria-label="Close panel">
              <X size={18} />
            </Button>
          </SheetClose>
        </SheetHeader>
        {children}
      </SheetContent>
    </SheetRoot>
  );
}
