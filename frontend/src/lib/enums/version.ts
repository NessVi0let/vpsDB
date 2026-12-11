export const versions = {
	ALPHA: { name: 'Alpha', timestamp: 1795964400000 }, // 2026-11-30 00:00:00 JST
	BETA: { name: 'Beta', timestamp: 1796998800000 }, // 2026-12-11 23:20:00 JST
	V1_0: { name: 'v1.0', timestamp: Number.POSITIVE_INFINITY }
} as const satisfies Record<string, { name: string; timestamp: number }>;

export const currentVersion: keyof typeof versions = 'V1_0';

export const getVersionKey = (date: Date): keyof typeof versions => {
	const timestamp = date.getTime();
	return (Object.keys(versions) as (keyof typeof versions)[]).find(
		(key) => timestamp <= versions[key].timestamp
	)!;
};
