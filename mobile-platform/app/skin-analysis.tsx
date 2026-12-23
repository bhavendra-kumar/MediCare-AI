import React, { useEffect, useRef, useState } from "react";

import {
    View,
    Text,
    StyleSheet,
    TouchableOpacity,
    Image,
    ScrollView,
    ActivityIndicator,
    Platform,
} from "react-native";

import * as ImagePicker
    from "expo-image-picker";

import {
    SafeAreaView
} from "react-native-safe-area-context";

import colors
    from "../src/constants/colors";

import {
    analyzeSkin
} from "../src/services/skinAnalysisService";

function formatSkinAnalysisText(raw: unknown): string {
    if (typeof raw === "string") return raw;
    if (raw && typeof raw === "object") {
        const obj = raw as {
            condition?: string;
            severity?: string;
            confidence?: number;
            recommendation?: string;
        };
        const lines: string[] = [];
        if (obj.condition) lines.push(obj.condition);
        if (obj.severity) lines.push(`Severity: ${obj.severity}`);
        if (typeof obj.confidence === "number") {
            lines.push(`Confidence: ${Math.round(obj.confidence)}%`);
        }
        if (obj.recommendation) lines.push("", obj.recommendation);
        return lines.join("\n").trim();
    }
    return "";
}

export default function SkinAnalysisScreen() {

    const [image, setImage] =
        useState<any>(null);

    const [analysis, setAnalysis] =
        useState("");

    const [errorMessage, setErrorMessage] =
        useState("");

    const [loading, setLoading] =
        useState(false);

    const submittingRef = useRef(false);
    const abortRef = useRef<AbortController | null>(null);

    useEffect(() => {
        return () => {
            abortRef.current?.abort();
        };
    }, []);

    const pickImage = async () => {
        if (submittingRef.current || loading) return;

        const result =
            await ImagePicker.launchImageLibraryAsync({
                mediaTypes:
                    ImagePicker.MediaTypeOptions.Images,

                quality: 0.85,
            });

        if (!result.canceled) {

            const selectedImage =
                result.assets[0];

            if (typeof selectedImage.fileSize === "number" && selectedImage.fileSize > 10 * 1024 * 1024) {
                setErrorMessage("Image must be smaller than 10 MB.");
                return;
            }

            setImage(selectedImage);
            setErrorMessage("");
            setAnalysis("");

            const formData =
                new FormData();

            if (Platform.OS === "web") {
                const response = await fetch(selectedImage.uri);
                const blob = await response.blob();
                formData.append("file", blob, "skin.jpg");
            } else {
                formData.append(
                    "file",
                    {
                        uri: selectedImage.uri,
                        type: selectedImage.mimeType || "image/jpeg",
                        name: selectedImage.fileName || "skin.jpg",
                    } as any
                );
            }

            const controller = new AbortController();
            abortRef.current = controller;
            submittingRef.current = true;

            try {
                setLoading(true);
                const response = await analyzeSkin(formData, {
                    signal: controller.signal,
                });
                setAnalysis(formatSkinAnalysisText(response?.analysis));
            } catch (error: unknown) {
                const msg = error instanceof Error ? error.message : "Failed to analyze image.";
                setErrorMessage(msg);
            } finally {
                submittingRef.current = false;
                abortRef.current = null;
                setLoading(false);
            }
        }
    };

    return (
        <SafeAreaView style={styles.container}>

            <ScrollView>

                <Text style={styles.title}>
                    Skin Analysis
                </Text>

                <TouchableOpacity
                    style={[styles.uploadButton, loading && { opacity: 0.6 }]}
                    onPress={pickImage}
                    disabled={loading}
                >

                    <Text style={styles.uploadText}>
                        {loading ? "Analyzing..." : "Upload Skin Image"}
                    </Text>

                </TouchableOpacity>

                {errorMessage ? (
                    <Text style={{ color: "#DC2626", marginTop: 12, fontSize: 14 }}>
                        {errorMessage}
                    </Text>
                ) : null}

                {image && (
                    <Image
                        source={{
                            uri: image.uri
                        }}
                        style={styles.image}
                    />
                )}

                {loading && (
                    <ActivityIndicator
                        size="large"
                        color={colors.primary}
                        style={{
                            marginTop: 30,
                        }}
                    />
                )}

                {analysis ? (
                    <View style={styles.resultCard}>

                        <Text style={styles.resultTitle}>
                            AI Analysis
                        </Text>

                        <Text style={styles.resultText}>
                            {analysis}
                        </Text>

                    </View>
                ) : null}

            </ScrollView>

        </SafeAreaView>
    );
}

const styles = StyleSheet.create({

    container: {
        flex: 1,
        backgroundColor:
            colors.background,

        paddingHorizontal: 20,
    },

    title: {
        marginTop: 10,

        fontSize: 32,
        fontWeight: "700",

        color: colors.text,
    },

    uploadButton: {
        marginTop: 30,

        height: 58,

        borderRadius: 18,

        backgroundColor:
            colors.primary,

        justifyContent: "center",
        alignItems: "center",
    },

    uploadText: {
        color: "#FFFFFF",

        fontWeight: "700",
        fontSize: 16,
    },

    image: {
        width: "100%",
        height: 320,

        borderRadius: 22,

        marginTop: 30,
    },

    resultCard: {
        marginTop: 30,

        backgroundColor:
            colors.white,

        borderRadius: 22,

        padding: 20,

        borderWidth: 1,
        borderColor:
            colors.border,
    },

    resultTitle: {
        fontSize: 22,
        fontWeight: "700",

        marginBottom: 18,

        color: colors.text,
    },

    resultText: {
        fontSize: 16,

        lineHeight: 28,

        color: colors.subText,
    },
});