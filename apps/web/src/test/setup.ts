// The side-effect import supplies the TypeScript matcher augmentation.
import '@testing-library/jest-dom/vitest';

import * as matchers from '@testing-library/jest-dom/matchers';
import { expect } from 'vitest';

// Register DOM matchers on Vitest's own `expect` instance. Importing the
// convenience entry point alone does not extend the instance used by tests
// when more than one Vitest entry is present in a workspace install.
expect.extend(matchers);
