import type { EAlertType } from './constants';

export interface IToast {
	type: EAlertType;
	message: string;
	id: number;
}

export interface ISubscribeArgs {
	email: string;
	turnstileToken?: string;
}

export interface ISubscribeResponse {
	message: string;
}

export type TIqama = {
	time: string;
	changed_on?: string;
	seconds_since_midnight_utc: number | null;
};

export type TAttribution = {
	text: string;
	url: string;
	report_url: string;
	claim_url?: string;
};

export interface IMasjid {
	iqamas: Record<string, TIqama>;
	jumas: string[];
	jumas_seconds_since_midnight_utc: (number | null)[];
	display_name: string;
	address: string;
	website: string;
	last_updated: string;
	latitude?: number;
	longitude?: number;
	/** Destination for directions, where the name and address lead elsewhere. */
	directions?: string;
	attribution?: TAttribution;
}

export type TMasjidsJSON = {
	masjids: Record<string, IMasjid>;
};

export type TPrayer = {
	name: string;
	next: TPrayer;
};

export type TCoordinates = {
	latitude: number;
	longitude: number;
};

export type TDuration = {
	hours: number;
	minutes: number;
	seconds: number;
};
