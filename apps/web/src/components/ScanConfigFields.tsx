import type { ScanConfig } from '../types';

const KB = 1024;

export function ScanConfigFields({
  config,
  onChange,
  idPrefix,
}: {
  readonly config: ScanConfig;
  readonly onChange: (next: ScanConfig) => void;
  readonly idPrefix: string;
}) {
  const excludedId = `${idPrefix}-excluded`;
  const depthId = `${idPrefix}-max-depth`;
  const sizeId = `${idPrefix}-max-size`;

  return (
    <>
      <div className="form__row">
        <label className="form__label" htmlFor={excludedId}>
          额外排除目录（逗号分隔，按名称匹配）
        </label>
        <input
          id={excludedId}
          className="input"
          value={config.excluded_dirs.join(', ')}
          onChange={(event) =>
            onChange({
              ...config,
              excluded_dirs: event.target.value
                .split(',')
                .map((item) => item.trim())
                .filter(Boolean),
            })
          }
          placeholder="third_party, vendor"
        />
      </div>
      <div className="form__grid">
        <div className="form__row">
          <label className="form__label" htmlFor={depthId}>
            最大目录深度
          </label>
          <input
            id={depthId}
            className="input"
            type="number"
            min={1}
            value={config.max_depth}
            onChange={(event) =>
              onChange({ ...config, max_depth: Number(event.target.value) || 1 })
            }
          />
        </div>
        <div className="form__row">
          <label className="form__label" htmlFor={sizeId}>
            单文件大小上限（KB）
          </label>
          <input
            id={sizeId}
            className="input"
            type="number"
            min={1}
            value={Math.round(config.max_file_size_bytes / KB)}
            onChange={(event) =>
              onChange({
                ...config,
                max_file_size_bytes: Math.max(1, Number(event.target.value) || 1) * KB,
              })
            }
          />
        </div>
      </div>
      <div className="checkbox-stack">
        <label className="checkbox">
          <input
            type="checkbox"
            checked={config.follow_symlinks}
            onChange={(event) => onChange({ ...config, follow_symlinks: event.target.checked })}
          />
          <span>
            <strong>跟随符号链接</strong>
            <small>默认关闭；开启时会拒绝指向项目目录之外的链接。</small>
          </span>
        </label>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={config.respect_gitignore}
            onChange={(event) => onChange({ ...config, respect_gitignore: event.target.checked })}
          />
          <span>
            <strong>遵循项目里的 .gitignore</strong>
            <small>默认开启；关掉会连生成代码和 vendor 目录一起扫。</small>
          </span>
        </label>
      </div>
    </>
  );
}
