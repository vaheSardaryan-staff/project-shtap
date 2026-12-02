import { render } from "@testing-library/react";
import { MPSnackbarProvider, MPTooltipProvider } from "material-plus-ui";
import type { ReactNode } from "react";

export function renderUi(ui: ReactNode) {
  return render(<MPTooltipProvider><MPSnackbarProvider>{ui}</MPSnackbarProvider></MPTooltipProvider>);
}
